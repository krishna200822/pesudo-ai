import hashlib
import io
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4, uuid5
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from PIL import Image, UnidentifiedImageError

from . import new_families
from .jobs import JobError
from .perturbations import degraded_references, modify_scene, repeated_questions, shift_pixels
from .rendering import blender_path, render
from .store import now
from .truth import (
    CATEGORIES,
    TRUTH_VERSION,
    VALIDATION_VERSION,
    InvalidQuestion,
    answer,
    make_questions,
    measure,
    wording,
)
from .warehouse import CLASSES, FAMILY, DatasetConfig, crate_move_scene, generate_scene

router = APIRouter(prefix="/api/v1")
ASSET_FILES = {"image": "image.png", "mask": "mask.png", "overlay": "overlay.png"}


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(scene, record, output):
    errors = []
    expected_size = (scene["width"], scene["height"])
    try:
        with Image.open(output / "image.png") as image:
            if image.size != expected_size or image.mode != "RGB":
                errors.append("Image type or dimensions differ from the scene.")
            image.verify()
        if any(
            checksum(output / ASSET_FILES[name]) != record["sha256"][name] for name in ASSET_FILES
        ):
            errors.append("Artifact checksum mismatch.")
        visibility = measure(scene, output / "mask.png", record["isolated_areas"])
        if visibility != record["visibility"]:
            errors.append("Recorded visibility differs from the instance mask.")
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        errors.append(f"Unreadable or inconsistent artifacts ({type(exc).__name__}).")
        visibility = []

    ids, texts = set(), set()
    domain = new_families if scene["family"] in new_families.CATALOG else None
    for question in record["questions"]:
        issues = errors.copy()
        if question.get("variant_issue"):
            issues.append(question["variant_issue"])
        if question["id"] in ids or question["text"] in texts:
            issues.append("Duplicate question.")
        ids.add(question["id"])
        texts.add(question["text"])
        try:
            program = question["program"]
            if domain and program.get("family") != scene["family"]:
                raise InvalidQuestion("The question belongs to a different image family.")
            expected, refs = (domain.answer if domain else answer)(
                program, visibility, scene["width"]
            )
            if (
                expected != question["expected"]
                or refs != question["references"]
                or (domain.wording if domain else wording)(program) != question["text"]
                or question["program"]["category"] != question["category"]
            ):
                issues.append(
                    "Question text, expected answer or references differ from its program."
                )
        except (InvalidQuestion, KeyError) as exc:
            issues.append(str(exc))
        question["validation"] = {
            "status": "quarantined" if issues else "valid",
            "issues": list(dict.fromkeys(issues)),
        }
    return errors


def write_overlay(path):
    with Image.open(path / "mask.png") as im:
        masks = np.asarray(im, dtype=np.int32)
    colors = np.array(
        [(0, 0, 0, 0)]
        + [
            (int((97 * i) % 185 + 70), int((53 * i) % 185 + 70), int((149 * i) % 185 + 70), 115)
            for i in range(1, int(masks.max()) + 1)
        ],
        dtype=np.uint8,
    )
    Image.fromarray(colors[masks]).save(path / "overlay.png")


def build_dataset(
    store,
    dataset_id,
    config,
    progress,
    *,
    source=None,
    intervention=None,
    targets=None,
    scenario=None,
):
    records = []
    base = store.artifacts.resolve()
    destination = base / str(UUID(dataset_id))
    with TemporaryDirectory(prefix="staging-", dir=base) as folder:
        staging = Path(folder)
        seen = set()
        for index in range(config.scenes):
            progress("rendering", index)
            output = staging / str(index)
            output.mkdir()
            previous = source["scenes"][index] if source is not None else None
            if previous:
                scene = previous["scene"]
            elif scenario == "crate_move":
                scene = crate_move_scene(config.seed, config, index)
            else:
                generate = (
                    new_families.generate
                    if config.family in new_families.CATALOG
                    else generate_scene
                )
                scene = generate(config.seed + index, config)
            kind = intervention["type"] if intervention else None
            if kind == "occluder":
                scene = modify_scene(
                    scene, intervention["severity"], (targets or {}).get(index, ())
                )
            scene_id = str(uuid5(UUID(dataset_id), str(index)))
            images = None
            try:
                if kind is not None and kind != "occluder":
                    source_dir = base / source["id"] / str(index)
                    for key in ("mask", "image"):
                        asset = source_dir / ASSET_FILES[key]
                        if not asset.is_file() or checksum(asset) != previous["sha256"][key]:
                            raise JobError("A source scene artifact is missing or has changed.")
                    shutil.copyfile(source_dir / "mask.png", output / "mask.png")
                    images = shift_pixels(
                        source_dir / "image.png",
                        output / "image.png",
                        kind,
                        intervention["severity"],
                        scene["seed"],
                    )
                    isolated, renderer = previous["isolated_areas"], previous["renderer"]
                else:
                    isolated, renderer = render(scene, config.mode, output)
            except JobError:
                log = output / "blender.log"
                if log.is_file():
                    (store.root / "blender-last-error.log").write_bytes(log.read_bytes()[-12000:])
                raise
            log = output / "blender.log"
            if log.exists():
                log.unlink()
            write_overlay(output)
            hashes = {name: checksum(output / file) for name, file in ASSET_FILES.items()}
            if hashes["image"] in seen:
                raise JobError("Duplicate rendered scenes were detected.")
            seen.add(hashes["image"])
            visibility = measure(scene, output / "mask.png", isolated)
            if previous:
                degraded = degraded_references(output, images, visibility)
                questions = repeated_questions(previous, scene, visibility, scene_id, degraded)
            elif scenario == "crate_move":
                program = {"category": "spatial", "kinds": ["crate", "cone"]}
                expected, references = answer(program, visibility, scene["width"])
                questions = [
                    {
                        "id": f"{scene_id}-spatial",
                        "category": "spatial",
                        "program": program,
                        "text": wording(program),
                        "expected": expected,
                        "references": references,
                        "difficulty": "easy",
                    }
                ]
            elif config.family in new_families.CATALOG:
                questions = new_families.questions(scene, visibility, scene_id)
            else:
                questions = make_questions(scene, visibility, scene_id)
            progress("validating", index)
            record = {
                "id": scene_id,
                "index": index,
                "seed": scene["seed"],
                "scene": scene,
                "renderer": renderer,
                "isolated_areas": isolated,
                "visibility": visibility,
                "sha256": hashes,
                "questions": questions,
                "assets": {
                    key: f"/api/v1/datasets/{dataset_id}/scenes/{index}/{key}"
                    for key in ASSET_FILES
                },
            }
            record["validation_issues"] = validate(scene, record, output)
            records.append(record)
        all_questions = [q for record in records for q in record["questions"]]
        valid = sum(q["validation"]["status"] == "valid" for q in all_questions)
        if not valid and source is None:
            raise JobError("This dataset produced no valid question and image pairs.")
        meta = {
            "id": dataset_id,
            "name": config.name,
            "mode": config.mode,
            "seed": config.seed,
            "created_at": now(),
            "version": 1,
            "family": config.family,
            "config": config.model_dump(),
            "scene_count": len(records),
            "valid_questions": valid,
            "quarantined_questions": len(all_questions) - valid,
            "generator_version": records[0]["scene"]["version"],
            "truth_version": TRUTH_VERSION,
            "validation_version": VALIDATION_VERSION,
            "renderer": records[0]["renderer"],
            "preview": records[0]["assets"]["image"],
        }
        if source is not None:
            meta.update(parent_id=source["id"], intervention=intervention)
        if scenario is not None:
            meta["scenario"] = scenario
        progress("saving", len(records))
        destination.mkdir()
        try:
            for path in staging.iterdir():
                path.rename(destination / path.name)
            store.save_dataset(meta, records)
        except Exception:
            if destination.parent.resolve() == base:
                shutil.rmtree(destination)
            raise


def get_dataset(request, dataset_id):
    value = request.app.state.store.dataset(str(dataset_id))
    if value is None:
        raise HTTPException(404, "Dataset not found.")
    return value


@router.get("/image-families")
def families():
    enabled = blender_path() is not None
    return [
        {
            "id": FAMILY,
            "name": "Warehouse & Logistics",
            "description": "Rack inventory, object color, occlusion and relative position.",
            "available": True,
            "objects": [value[0] for value in CLASSES.values()],
            "categories": CATEGORIES,
            "modes": [{"id": "fast", "available": True}, {"id": "realistic", "available": enabled}],
            "max_scenes": 12,
        }
    ] + [
        {
            "id": key,
            "name": family["name"],
            "description": family["description"],
            "available": True,
            "objects": [value[0] for value in family["classes"].values()],
            "categories": family["categories"],
            "modes": [{"id": "fast", "available": True}],
            "max_scenes": 12,
        }
        for key, family in new_families.CATALOG.items()
    ]


@router.get("/datasets")
def list_datasets(
    request: Request, limit: int = Query(50, ge=1, le=50), offset: int = Query(0, ge=0)
):
    return request.app.state.store.datasets(limit, offset)


@router.post("/datasets", status_code=202)
def create_dataset(config: DatasetConfig, request: Request):
    if config.family != FAMILY and (config.mode != "fast" or config.occlusion):
        raise HTTPException(422, "This family supports Fast Mode without overlap.")
    if config.mode == "realistic" and blender_path() is None:
        raise HTTPException(409, "Realistic mode requires a configured Blender 4.5 executable.")
    return submit_dataset(config, request)


@router.post("/datasets/crate-move", status_code=202)
def create_crate_demo(request: Request, seed: int = Query(42, ge=0, le=2_147_483_647)):
    config = DatasetConfig(name="Judging demo · Crate move", seed=seed, scenes=2)
    return submit_dataset(config, request, scenario="crate_move")


def submit_dataset(config, request, *, scenario=None):
    store, jobs = request.app.state.store, request.app.state.jobs
    dataset_id = str(uuid4())
    try:
        return jobs.submit(
            "dataset",
            dataset_id,
            config.scenes,
            lambda progress: build_dataset(store, dataset_id, config, progress, scenario=scenario),
        )
    except JobError as exc:
        raise HTTPException(429, str(exc)) from exc


@router.get("/datasets/{dataset_id}")
def dataset(dataset_id: UUID, request: Request):
    return get_dataset(request, dataset_id)


@router.get("/datasets/{dataset_id}/scenes/{index}/{asset}")
def scene_asset(dataset_id: UUID, index: int, asset: str, request: Request):
    store = request.app.state.store
    file = ASSET_FILES.get(asset)
    if file is None or not store.row(
        "SELECT 1 FROM scenes WHERE dataset_id=? AND sample_index=?",
        (str(dataset_id), index),
    ):
        raise HTTPException(404, "Scene artifact not found.")
    path = store.artifacts / str(dataset_id) / str(index) / file
    if not path.is_file():
        raise HTTPException(404, "Scene artifact missing from local storage.")
    return FileResponse(path, media_type="image/png")


@router.get("/datasets/{dataset_id}/export")
def dataset_export(dataset_id: UUID, request: Request):
    dataset = get_dataset(request, dataset_id)
    base = request.app.state.store.artifacts / str(dataset_id)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for scene in dataset["scenes"]:
            artifacts = {}
            for kind, name in ASSET_FILES.items():
                path = base / str(scene["index"]) / name
                relative = f"scenes/{scene['index']:03d}/{name}"
                if not path.is_file() or checksum(path) != scene["sha256"][kind]:
                    raise HTTPException(409, "A dataset artifact is missing or has changed.")
                archive.write(path, relative)
                artifacts[kind] = relative
            scene["assets"] = artifacts
        archive.writestr("manifest.json", json.dumps(dataset, indent=2))
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="pesduo-dataset-{dataset_id}.zip"',
        },
    )
