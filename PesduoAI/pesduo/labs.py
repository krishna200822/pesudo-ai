from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .analysis import SCORED, rate
from .datasets import build_dataset, get_dataset
from .evaluations import run_detail
from .jobs import JobError
from .perturbations import OPTIONS, VARIANT_VERSION
from .rendering import blender_path
from .warehouse import FAMILY, DatasetConfig

router = APIRouter(prefix="/api/v1/labs")


class VariantConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: UUID
    type: Literal["occluder", "brightness", "gaussian_noise", "blur"]
    severity: int = Field(ge=1, le=3)
    source_run_id: UUID | None = None


@router.get("/capabilities")
def capabilities():
    return [
        {"id": key, "lab": lab, "label": title, "severity": [1, 2, 3]}
        for key, (lab, title) in OPTIONS.items()
    ]


@router.post("/variants", status_code=202)
def variant(data: VariantConfig, request: Request):
    source = get_dataset(request, data.dataset_id)
    if source["family"] != FAMILY:
        raise HTTPException(422, "These interventions currently support Warehouse & Logistics.")
    store, jobs = request.app.state.store, request.app.state.jobs
    if source.get("parent_id"):
        raise HTTPException(409, "Choose an original dataset for a controlled experiment.")
    if data.type == "occluder" and source["mode"] == "realistic" and blender_path() is None:
        raise HTTPException(409, "Configure Blender before re-rendering this dataset.")
    targets = {}
    if data.source_run_id:
        if data.type != "occluder":
            raise HTTPException(422, "Failure targeting is available for rack occlusion.")
        baseline = run_detail(store, data.source_run_id)
        if baseline["status"] != "completed" or baseline["dataset_id"] != source["id"]:
            raise HTTPException(409, "Choose a completed evaluation from the source dataset.")
        for response in baseline["responses"]:
            if response["status"] == "incorrect" and response.get("references"):
                targets.setdefault(response["scene_index"], response["references"])
    dataset_id = str(uuid4())
    label = OPTIONS[data.type][1]
    config = DatasetConfig(
        **{
            **source["config"],
            "name": f"{source['name'][:45]} · {label} {data.severity}",
        }
    )
    change = {
        "type": data.type,
        "label": label,
        "lab": OPTIONS[data.type][0],
        "severity": data.severity,
        "version": VARIANT_VERSION,
        "source_run_id": str(data.source_run_id) if data.source_run_id else None,
        "targeted_scenes": len(targets),
    }
    try:
        return jobs.submit(
            "variant",
            dataset_id,
            source["scene_count"],
            lambda progress: build_dataset(
                store,
                dataset_id,
                config,
                progress,
                source=source,
                intervention=change,
                targets=targets,
            ),
        )
    except JobError as exc:
        raise HTTPException(429, str(exc)) from exc


@router.get("/paired")
def paired(original_run_id: UUID, variant_run_id: UUID, request: Request):
    store = request.app.state.store
    original = run_detail(store, original_run_id)
    variant = run_detail(store, variant_run_id)
    source = get_dataset(request, variant["dataset_id"])
    if (
        source.get("parent_id") != original["dataset_id"]
        or original["model"]["id"] != variant["model"]["id"]
        or original["model"]["revision"] != variant["model"]["revision"]
        or original["scorer_version"] != variant["scorer_version"]
        or original["inference"] != variant["inference"]
        or original["inference"] is None
        or original["status"] != "completed"
        or variant["status"] != "completed"
    ):
        raise HTTPException(
            409, "Select completed source and linked variant runs with matching model and scorer."
        )
    question_map = {
        question["id"]: question for scene in source["scenes"] for question in scene["questions"]
    }
    variant_by_source = {
        question_map[response["question_id"]]["source_question_id"]: response
        for response in variant["responses"]
    }
    invalidated_ids = {
        q["source_question_id"]
        for q in question_map.values()
        if q["validation"]["status"] != "valid"
    }
    matched = [
        (response, variant_by_source[response["question_id"]])
        for response in original["responses"]
        if response["question_id"] in variant_by_source
    ]
    scored = [
        (left, right)
        for left, right in matched
        if left["status"] in SCORED and right["status"] in SCORED
    ]
    n = len(scored)
    base_correct = sum(left["status"] == "correct" for left, _ in scored)
    variant_correct = sum(right["status"] == "correct" for _, right in scored)
    return {
        "source_run_id": original["id"],
        "variant_run_id": variant["id"],
        "source_dataset_id": original["dataset_id"],
        "variant_dataset_id": variant["dataset_id"],
        "model": original["model"],
        "intervention": source["intervention"],
        "baseline_eligible": original["eligible"],
        "variant_eligible": variant["eligible"],
        "paired_questions": len(matched),
        "paired_scored": n,
        "invalidated_baseline_questions": sum(
            response["question_id"] in invalidated_ids for response in original["responses"]
        ),
        "paired_unscored": len(matched) - n,
        "baseline_correct": base_correct,
        "variant_correct": variant_correct,
        "baseline_accuracy": rate(base_correct, n),
        "variant_accuracy": rate(variant_correct, n),
        "degradation": rate(base_correct - variant_correct, n),
        "paired_provider_failures": sum(
            left["status"] == "provider_error" or right["status"] == "provider_error"
            for left, right in matched
        ),
    }
