import base64
import io
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from pesduo.api import create_app
from pesduo.connections import CloudVisionModel, ConnectionConfig
from pesduo.datasets import validate
from pesduo.model import ModelText
from tests.test_warehouse import wait_for


class EvaluationFixture:
    revision = "fixture-v1"

    def __init__(self, ident, reply):
        self.model_id = ident
        self.reply = reply

    def info(self):
        return {
            "id": self.model_id,
            "revision": self.revision,
            "status": "verified",
            "provider": "isolated test fixture",
        }

    def evaluate(self, png, question):
        assert png.startswith(b"\x89PNG")
        return ModelText(self.reply, 20, False, {})


def build(client, config):
    result = client.post("/api/v1/datasets", json=config)
    assert result.status_code == 202, result.text
    target = wait_for(client, result.json())["target"]
    return client.get(f"/api/v1/datasets/{target}").json()


@pytest.mark.parametrize(
    "family,category", [("kitchen_household", "containment"), ("board_games_patterns", "alignment")]
)
def test_fast_family_repeatability_validation_and_export(tmp_path, family, category):
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        payload = {"name": "Family checks", "family": family, "scenes": 2, "seed": 15}
        first = build(client, payload)
        second = build(client, payload)
        assert first["family"] == family
        for left, right in zip(first["scenes"], second["scenes"], strict=True):
            assert left["sha256"] == right["sha256"]
            assert left["sha256"]["image"] != left["sha256"]["mask"]
            assert left["visibility"] and all(item["clear"] for item in left["visibility"])
            assert any(
                q["category"] == category and q["validation"]["status"] == "valid"
                for q in left["questions"]
            )
        scene = first["scenes"][0]
        scene["questions"][0]["expected"] = "777"
        validate(scene["scene"], scene, tmp_path / "artifacts" / first["id"] / "0")
        assert scene["questions"][0]["validation"]["status"] == "quarantined"
        export = client.get(f"/api/v1/datasets/{first['id']}/export")
        with ZipFile(io.BytesIO(export.content)) as archive:
            assert json.loads(archive.read("manifest.json"))["family"] == family
        assert (
            client.post("/api/v1/datasets", json={**payload, "mode": "realistic"}).status_code
            == 422
        )


def test_crate_move_provenance_and_common_model_comparison(tmp_path, monkeypatch):
    app = create_app(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        monkeypatch.setattr(app.state, "model", EvaluationFixture("fixture-a", "yes"))
        monkeypatch.setattr(
            app.state, "extra_models", {"fixture-b": EvaluationFixture("fixture-b", "no")}
        )
        assert len(client.get("/api/v1/image-families").json()) == 3
        job = client.post("/api/v1/datasets/crate-move", params={"seed": 5})
        target = wait_for(client, job.json())["target"]
        data = client.get(f"/api/v1/datasets/{target}").json()
        a, b = data["scenes"]
        assert a["seed"] == b["seed"]
        assert a["scene"]["objects"][1:] == b["scene"]["objects"][1:]
        left_crate, right_crate = a["scene"]["objects"][0], b["scene"]["objects"][0]
        assert left_crate["x"] < 0 < right_crate["x"]
        assert {**left_crate, "x": right_crate["x"]} == right_crate
        assert a["questions"][0]["text"] == b["questions"][0]["text"]
        assert [a["questions"][0]["expected"], b["questions"][0]["expected"]] == ["yes", "no"]
        runs = []
        for model in ("fixture-a", "fixture-b"):
            accepted = client.post(
                "/api/v1/evaluations", json={"dataset_id": target, "model_id": model}
            )
            runs.append(wait_for(client, accepted.json())["target"])
        report = client.get(
            "/api/v1/evaluations/compare", params={"left_run_id": runs[0], "right_run_id": runs[1]}
        ).json()
        assert report["dataset_id"] == target and report["paired_scored"] == 2
        assert report["paired_accuracy"] == [0.5, 0.5]
        assert [v["model"]["id"] for v in report["models"]] == ["fixture-a", "fixture-b"]
        assert all(len(v["wrong_answers"]) == 1 for v in report["models"])


def test_cloud_session_tls_budget_and_disconnect(tmp_path, monkeypatch):
    monkeypatch.setenv("PESDUO_REMOTE_MAX_REQUESTS", "2")
    key = "fixture-api-key-only"
    calls = []

    def infer(self, png, question):
        calls.append((png[:4], question))
        return ModelText("blue", 10, False, {}, "verified-exact-model")

    monkeypatch.setattr(CloudVisionModel, "evaluate", infer)
    profile = {
        "provider": "openai",
        "model_id": "exact-model",
        "api_key": key,
        "max_requests": 2,
        "authorized": True,
    }
    with TestClient(create_app(tmp_path), base_url="https://localhost") as client:
        assert (
            client.post("http://localhost/api/v1/models/connect", json=profile).status_code == 403
        )
        assert (
            client.post("/api/v1/models/connect", json={**profile, "authorized": False}).status_code
            == 422
        )
        assert (
            client.post("/api/v1/models/connect", json={**profile, "max_requests": 3}).status_code
            == 403
        )
        assert calls == []
        connected = client.post("/api/v1/models/connect", json=profile)
        assert connected.status_code == 200, connected.text
        assert key not in connected.text
        assert (
            "HttpOnly" in connected.headers["Set-Cookie"]
            and "Secure" in connected.headers["Set-Cookie"]
        )
        assert len(calls) == 1 and calls[0][0] == b"\x89PNG"
        data = connected.json()
        assert data["id"] == "exact-model" and data["revision"] == "verified-exact-model"
        assert data["remaining_requests"] == 1
        dataset = build(client, {"name": "Budget checks", "scenes": 1})
        evaluation = {
            "dataset_id": dataset["id"],
            "model_id": data["id"],
            "connection_id": data["connection_id"],
        }
        assert client.post("/api/v1/evaluations", json=evaluation).status_code == 409
        assert (
            client.post(
                "/api/v1/evaluations", json={**evaluation, "connection_id": "another-session"}
            ).status_code
            == 404
        )
        result = client.post("/api/v1/evaluations", json={**evaluation, "max_samples": 1})
        target = wait_for(client, result.json())["target"]
        assert key not in client.get(f"/api/v1/reports/{target}").text
        assert client.get("/api/v1/models").json()[0]["remaining_requests"] == 0
        assert (
            client.delete("/api/v1/models/connections/" + data["connection_id"]).status_code == 204
        )
        assert client.get("/api/v1/models").json() == []


def test_provider_spec_uses_fixed_https_hosts_and_binary_image():
    for provider, host in (
        ("openai", "api.openai.com"),
        ("gemini", "generativelanguage.googleapis.com"),
        ("anthropic", "api.anthropic.com"),
    ):
        model = CloudVisionModel(
            ConnectionConfig(
                provider=provider,
                model_id="exact-model",
                api_key="fixture-api-key-only",
                max_requests=2,
                authorized=True,
            )
        )
        url, headers, payload = model._request_spec("encoded-image", "A color question?")
        assert url.startswith("https://" + host + "/")
        assert "fixture-api-key-only" in str(headers) and "fixture-api-key-only" not in url
        text = json.dumps(payload)
        assert all(item in text for item in ("encoded-image", "A color question?"))


def test_private_https_demo_requires_password(tmp_path, monkeypatch):
    monkeypatch.setenv("PESDUO_PUBLIC_HOST", "judging.example")
    monkeypatch.setenv("PESDUO_DEMO_PASSWORD", "fixture-only-password")
    with TestClient(create_app(tmp_path), base_url="https://judging.example") as client:
        credential = base64.b64encode(b"demo:fixture-only-password").decode("ascii")
        headers = {"Authorization": "Basic " + credential}
        assert client.get("/api/v1/health").status_code == 401
        assert (
            client.get("http://judging.example/api/v1/health", headers=headers).status_code == 403
        )
        assert client.get("/api/v1/health", headers=headers).json()["scope"] == "private HTTPS demo"
