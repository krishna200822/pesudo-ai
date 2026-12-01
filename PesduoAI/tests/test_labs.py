from fastapi.testclient import TestClient

from pesduo.api import create_app
from pesduo.model import ModelText
from tests.test_warehouse import wait_for


class ConstantTextFixture:
    model_id = "isolated-paired-fixture"
    revision = "test"

    def info(self):
        return {"id": self.model_id, "revision": self.revision, "status": "verified"}

    def evaluate(self, image_bytes, question):
        return ModelText("2", 1, False, {})


def test_linked_variants_mask_render_revalidation_and_paired_run(tmp_path, monkeypatch):
    app = create_app(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        monkeypatch.setattr(app.state, "model", ConstantTextFixture())
        generated = client.post("/api/v1/datasets", json={"name": "Original", "scenes": 2})
        original_id = wait_for(client, generated.json())["target"]
        original = client.get("/api/v1/datasets/" + original_id).json()
        variants = {}
        for kind in ("brightness", "gaussian_noise", "blur", "occluder"):
            response = client.post(
                "/api/v1/labs/variants",
                json={
                    "dataset_id": original_id,
                    "type": kind,
                    "severity": 2,
                },
            )
            assert response.status_code == 202, response.text
            derived = wait_for(client, response.json())["target"]
            detail = client.get("/api/v1/datasets/" + derived).json()
            assert detail["parent_id"] == original_id
            assert detail["intervention"]["type"] == kind
            left, right = original["scenes"][0], detail["scenes"][0]
            assert left["sha256"]["image"] != right["sha256"]["image"]
            assert (left["sha256"]["mask"] == right["sha256"]["mask"]) is (kind != "occluder")
            assert {q["source_question_id"] for q in right["questions"]} == {
                q["id"] for q in left["questions"] if q["validation"]["status"] == "valid"
            }
            variants[kind] = detail
        assert (
            client.post(
                "/api/v1/labs/variants",
                json={
                    "dataset_id": original_id,
                    "type": "blur",
                    "severity": 4,
                },
            ).status_code
            == 422
        )
        eval_ids = []
        for dataset in (original, variants["brightness"]):
            created = client.post(
                "/api/v1/evaluations",
                json={
                    "model_id": ConstantTextFixture.model_id,
                    "dataset_id": dataset["id"],
                },
            )
            assert created.status_code == 202
            eval_ids.append(wait_for(client, created.json())["target"])
        params = {"original_run_id": eval_ids[0], "variant_run_id": eval_ids[1]}
        paired = client.get("/api/v1/labs/paired", params=params)
        assert paired.status_code == 200, paired.text
        result = paired.json()
        assert result["paired_scored"] > 0
        assert result["degradation"] == 0
        assert result["paired_questions"] == result["paired_scored"] + result["paired_unscored"]
        invalid = client.get(
            "/api/v1/labs/paired", params={**params, "variant_run_id": eval_ids[0]}
        )
        assert invalid.status_code == 409
