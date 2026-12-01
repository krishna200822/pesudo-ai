import pytest
from fastapi.testclient import TestClient

from pesduo.api import create_app
from pesduo.store import Store


def test_health_errors_and_local_boundary(tmp_path):
    app = create_app(tmp_path, tmp_path / "no-web")
    with TestClient(app, base_url="http://localhost") as client:
        response = client.get("/api/v1/health")
        assert response.json()["status"] == "ready"
        assert response.headers["X-Correlation-ID"]
        assert client.get("/api/v1/ready").json() == {"database": "available"}
        invalid = client.get("/api/v1/jobs/invalid")
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "invalid_input"
        assert client.get("/api/v1/missing").status_code == 404
        assert client.get("/").status_code == 503
        assert client.get("/api/v1/health", headers={"Host": "example.org"}).status_code == 400
        assert (
            client.post("/api/v1/jobs", headers={"Origin": "https://example.org"}).status_code
            == 403
        )


def test_interrupted_jobs_are_reconciled(tmp_path):
    store = Store(tmp_path)
    with store.transaction() as db:
        db.execute(
            "INSERT INTO jobs VALUES ('job','dataset','running','render',0,1,NULL,NULL,'t','t')"
        )
    with TestClient(create_app(tmp_path), base_url="http://localhost"):
        assert Store(tmp_path).row("SELECT status FROM jobs WHERE id='job'")["status"] == "failed"


def test_only_one_app_schedules_jobs_per_workspace(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://localhost"):
        with pytest.raises(RuntimeError, match="already owns"), TestClient(create_app(tmp_path)):
            pytest.fail("A duplicate app started with the same workspace.")
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        assert client.get("/api/v1/health").status_code == 200
