import csv
import io

from fastapi.testclient import TestClient

from pesduo.analysis import blind_spots, summary
from pesduo.api import create_app
from pesduo.model import ModelError, ModelText
from tests.test_warehouse import wait_for


def test_metrics_use_actual_denominators():
    items = [
        {"status": status, "category": "counting", "latency_ms": latency, "usage": {}}
        for status, latency in (
            ("correct", 100),
            ("incorrect", 300),
            ("incorrect", 200),
            ("provider_error", None),
            ("unparseable", 500),
            ("refused", 500),
        )
    ]
    result = summary(items, 8)
    assert result["accuracy"] == 1 / 3
    assert result["coverage"] == 3 / 8
    assert result["reliability"] == 5 / 6
    assert result["latency_median_ms"] == 300
    assert result["latency_p95_ms"] == 500
    assert summary([])["accuracy"] is None
    report = blind_spots(items)["categories"][0]
    assert report["signal"] == "insufficient"
    assert report["failure_rate"] == 2 / 3
    assert len(report["examples"]) == 2


def test_isolated_model_fixture_errors_idempotence_and_exports(tmp_path, monkeypatch):
    app = create_app(tmp_path)
    base = "http://localhost"
    with TestClient(app, base_url=base) as client:
        assert client.get("/api/v1/dashboard").json()["counts"]["datasets"] == 0

        class LocalTestAdapter:
            model_id = "isolated-test-fixture"
            revision = "test"
            calls = 0
            verified = False

            def info(self):
                return {
                    "id": self.model_id,
                    "revision": self.revision,
                    "status": "verified" if self.verified else "unverified",
                }

            def verify(self):
                self.verified = True
                return self.info()

            def evaluate(self, image_bytes, question):
                self.calls += 1
                assert image_bytes.startswith(b"\x89PNG")
                assert isinstance(question, str)
                if self.calls == 1:
                    raise ModelError("Test provider failure.")
                if self.calls == 2:
                    return ModelText("I cannot answer.", 1, True, {})
                if self.calls == 3:
                    return ModelText("detailed ambiguous response", 2, False, {})
                return ModelText("yes", 3, False, {})

        fixture = LocalTestAdapter()
        monkeypatch.setattr(app.state, "model", fixture)
        generated = client.post("/api/v1/datasets", json={"name": "Real test render", "scenes": 2})
        dataset = wait_for(client, generated.json())["target"]
        body = {
            "model_id": fixture.model_id,
            "dataset_id": dataset,
            "max_samples": 5,
            "request_id": "89f27ed9-56db-42f0-833e-5447c7a42f40",
        }
        assert client.post("/api/v1/evaluations", json=body).status_code == 409
        assert client.post("/api/v1/models/verify").json()["status"] == "verified"
        first = client.post("/api/v1/evaluations", json=body).json()
        repeated = client.post("/api/v1/evaluations", json=body).json()
        assert first["id"] == repeated["id"]
        task = wait_for(client, first)
        run_id = task["target"]
        result = client.get(f"/api/v1/evaluations/{run_id}").json()
        assert result["metrics"]["processed"] == fixture.calls == 5
        assert result["metrics"]["provider_error"] == 1
        assert [row["status"] for row in result["responses"][:3]] == [
            "provider_error",
            "refused",
            "unparseable",
        ]
        exported = client.get(f"/api/v1/reports/{run_id}")
        assert exported.json()["dataset"]["id"] == dataset
        response = client.get(f"/api/v1/reports/{run_id}?format=csv")
        assert len(list(csv.DictReader(io.StringIO(response.text)))) == 5
        assert client.get("/api/v1/dashboard").json()["counts"]["completed_runs"] == 1
