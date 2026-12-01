import io
import json
import time
from zipfile import ZipFile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from pesduo.api import create_app
from pesduo.datasets import checksum, validate
from pesduo.truth import InvalidQuestion, answer, measure


def wait_for(client, job, deadline=10):
    cutoff = time.monotonic() + deadline
    while time.monotonic() < cutoff:
        data = client.get(f"/api/v1/jobs/{job['id']}").json()
        if data["status"] in {"completed", "failed"}:
            assert data["status"] == "completed", data
            return data
        time.sleep(0.025)
    pytest.fail("Job did not reach a terminal state.")


def test_mask_math_boxes_partial_and_ties(tmp_path):
    mask = np.array([[1, 1, 0, 2, 2], [1, 0, 0, 2, 2]], dtype=np.uint16)
    mask = np.repeat(np.repeat(mask, 8, axis=0), 8, axis=1)
    path = tmp_path / "mask.png"
    Image.fromarray(mask).save(path)
    metadata = {
        "width": 40,
        "height": 16,
        "objects": [
            {"id": 1, "kind": "carton", "row": 1, "color": "red"},
            {"id": 2, "kind": "barrel", "row": 1, "color": "green"},
        ],
    }
    visible = measure(metadata, path, {"1": 256, "2": 256})
    assert visible[0]["fraction"] == 0.75
    assert visible[0]["bbox"] == [0, 0, 16, 16]
    assert answer({"category": "counting", "kinds": ["carton"]}, visible, 40) == ("1", [1])
    assert (
        answer({"category": "comparison", "kinds": ["carton", "barrel"]}, visible, 40)[0] == "equal"
    )
    assert answer({"category": "spatial", "kinds": ["carton", "barrel"]}, visible, 40)[0] == "yes"
    borderline = measure(metadata, path, {"1": 400, "2": 256})
    with pytest.raises(InvalidQuestion):
        answer({"category": "counting", "kinds": ["carton"]}, borderline, 40)


def test_dataset_repeatability_export_quarantine_and_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("PESDUO_BLENDER", str(tmp_path / "missing-blender"))
    data = {"name": "Warehouse smoke", "scenes": 2, "seed": 42, "occlusion": True}
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        assert client.get("/api/v1/datasets").json() == []
        assert client.post("/api/v1/datasets", json={**data, "scenes": 13}).status_code == 422
        assert (
            client.post("/api/v1/datasets", json={**data, "mode": "realistic"}).status_code == 409
        )
        outputs = []
        for _ in range(2):
            response = client.post("/api/v1/datasets", json=data)
            assert response.status_code == 202
            result = wait_for(client, response.json())
            outputs.append(client.get(f"/api/v1/datasets/{result['target']}").json())
        first, second = outputs
        assert first["valid_questions"] >= 6
        assert first["id"] != second["id"]
        for left, right in zip(first["scenes"], second["scenes"], strict=True):
            assert left["sha256"] == right["sha256"]
            assert left["visibility"] == right["visibility"]
            assert [q["expected"] for q in left["questions"]] == [
                q["expected"] for q in right["questions"]
            ]
        export = client.get(f"/api/v1/datasets/{first['id']}/export")
        with ZipFile(io.BytesIO(export.content)) as archive:
            assert len(archive.namelist()) == 7
            contents = json.loads(archive.read("manifest.json"))
            assert contents["valid_questions"] == first["valid_questions"]
            with Image.open(
                io.BytesIO(archive.read(contents["scenes"][0]["assets"]["mask"]))
            ) as mask:
                assert mask.size == (800, 500)
        scene = first["scenes"][0]
        folder = tmp_path / "artifacts" / first["id"] / "0"
        assert checksum(folder / "image.png") == scene["sha256"]["image"]
        scene["questions"][0]["expected"] = "improper"
        validate(scene["scene"], scene, folder)
        assert scene["questions"][0]["validation"]["status"] == "quarantined"
        (folder / "image.png").write_bytes(b"not a PNG")
        assert validate(scene["scene"], scene, folder)
        assert client.get(f"/api/v1/datasets/{first['id']}/export").status_code == 409
    with TestClient(create_app(tmp_path), base_url="http://localhost") as client:
        assert len(client.get("/api/v1/datasets").json()) == 2
