import csv
import hashlib
import io
import json
import logging
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from . import scoring
from .analysis import SCORED, blind_spots, breakdown, rate, summary
from .connections import (
    PROBE_SLOT,
    PROVIDERS,
    SESSION_COOKIE,
    SESSION_SECONDS,
    CloudVisionModel,
    ConnectionConfig,
)
from .datasets import get_dataset
from .jobs import JobError
from .model import PARAMETERS, PROMPT_VERSION, ModelError
from .store import now

router = APIRouter(prefix="/api/v1")
logger = logging.getLogger("pesduo.evaluations")


class EvaluationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: UUID
    model_id: str = Field(min_length=1, max_length=200)
    connection_id: str | None = Field(default=None, min_length=1, max_length=64)
    max_samples: int = Field(default=60, ge=1, le=60)
    request_id: UUID | None = None


def eligible(dataset):
    return [
        (scene, question)
        for scene in dataset["scenes"]
        for question in scene["questions"]
        if question["validation"]["status"] == "valid"
    ]


def evaluate_run(store, run_id, dataset, pairs, model, progress, model_info):
    settings = model.contract() if hasattr(model, "contract") else PARAMETERS
    model_provenance = json.dumps(
        {
            **{
                key: value
                for key, value in model_info.items()
                if key not in {"connection_id", "remaining_requests"}
            },
            "inference": {"prompt_version": PROMPT_VERSION, "parameters": settings},
        }
    )
    with store.transaction() as db:
        db.execute(
            "INSERT INTO runs VALUES (?,?,?,?,?)",
            (run_id, dataset["id"], model_provenance, now(), scoring.VERSION),
        )
    loaded_images = {}
    for index, (scene, question) in enumerate(pairs):
        progress("evaluating", index)
        scene_index = scene["index"]
        if scene_index not in loaded_images:
            image_path = store.artifacts / dataset["id"] / str(scene_index) / "image.png"
            try:
                data = image_path.read_bytes()
                loaded_images[scene_index] = (
                    data if hashlib.sha256(data).hexdigest() == scene["sha256"]["image"] else None
                )
            except OSError:
                loaded_images[scene_index] = None
        image = loaded_images[scene_index]
        result = {
            "question_id": question["id"],
            "scene_id": scene["id"],
            "scene_index": scene_index,
            "width": scene["scene"]["width"],
            "height": scene["scene"]["height"],
            "image": scene["assets"]["image"],
            "overlay": scene["assets"]["overlay"],
            "category": question["category"],
            "difficulty": question["difficulty"],
            "question": question["text"],
            "expected": question["expected"],
            "references": question["references"],
            "annotations": [o for o in scene["visibility"] if o["id"] in question["references"]],
            "answer": None,
            "raw": None,
            "latency_ms": None,
            "usage": {},
            "error": None,
        }
        if image is None:
            result.update(
                status="invalid_artifact", error="Image missing or changed since validation."
            )
        else:
            try:
                response = model.evaluate(image, question["text"])
                answer, status = scoring.score(response, question)
                result.update(
                    answer=answer,
                    status=status,
                    raw=response.text,
                    usage=response.usage,
                    latency_ms=response.latency_ms,
                )
            except ModelError as exc:
                result.update(status="provider_error", error=str(exc))
        with store.transaction() as db:
            db.execute(
                "INSERT INTO responses VALUES (?,?,?,?)",
                (run_id, question["id"], index, json.dumps(result)),
            )
        progress("evaluating", index + 1)


def public_run(dbrow):
    model = json.loads(dbrow["model_id"])
    inference = model.pop("inference", None)
    return {
        "id": dbrow["id"],
        "dataset_id": dbrow["dataset_id"],
        "model": model,
        "inference": inference,
        "created_at": dbrow["created_at"],
        "scorer_version": dbrow["scorer_version"],
        "status": dbrow["status"],
        "eligible": dbrow["total"],
        "processed": dbrow["done"],
        "job_id": dbrow["job_id"],
        "dataset_name": dbrow["dataset_name"],
    }


RUNS_SELECT = """
SELECT r.*, d.name AS dataset_name, j.status, j.total, j.done, j.id AS job_id
FROM runs r JOIN datasets d ON d.id=r.dataset_id
JOIN jobs j ON (j.target=r.id AND j.kind='evaluation')
"""


def run_detail(store, run_id):
    raw = store.row(RUNS_SELECT + " WHERE r.id=?", (str(run_id),))
    if raw is None:
        raise HTTPException(404, "Evaluation not found.")
    run = public_run(raw)
    responses = [
        json.loads(row["document"])
        for row in store.rows(
            "SELECT document FROM responses WHERE run_id=? ORDER BY ordinal",
            (str(run_id),),
        )
    ]
    run.update(
        {
            "metrics": summary(responses, run["eligible"]),
            "by_category": breakdown(responses, "category"),
            "by_difficulty": breakdown(responses, "difficulty"),
            "blind_spots": blind_spots(responses),
            "responses": responses,
        }
    )
    return run


@router.get("/models")
def models(request: Request):
    return [model.info() for model in local_models(request) + remote_models(request)]


def local_models(request):
    state = request.app.state
    return ([state.model] if state.model else []) + list(state.extra_models.values())


def remote_models(request):
    return request.app.state.connections.models(request.cookies.get(SESSION_COOKIE))


@router.get("/models/providers")
def model_providers(request: Request):
    limit = request.app.state.provider_limit
    return {"providers": PROVIDERS, "max_requests": limit, "https": request.url.scheme == "https"}


@router.post("/models/connect")
def connect_model(config: ConnectionConfig, request: Request, response: Response):
    if request.url.scheme != "https":
        raise HTTPException(403, "Provider keys require an HTTPS Pesduo session.")
    limit = request.app.state.provider_limit
    if not limit or config.max_requests > limit:
        raise HTTPException(403, "The operator has not authorized that provider request budget.")
    if not PROBE_SLOT.acquire(blocking=False):
        raise HTTPException(429, "Another provider connection test is in progress.")
    sessions = request.app.state.connections
    session = request.cookies.get(SESSION_COOKIE)
    try:
        sessions.check_capacity(session)
        model = CloudVisionModel(config)
        model.reserve(1)
        model.verify()
        session = sessions.add(session, model)
    except ModelError as exc:
        raise HTTPException(502, str(exc)) from exc
    finally:
        PROBE_SLOT.release()
    response.set_cookie(
        SESSION_COOKIE,
        session,
        httponly=True,
        samesite="strict",
        secure=True,
        max_age=SESSION_SECONDS,
        path="/api/v1",
    )
    return model.info()


@router.delete("/models/connections/{connection_id}", status_code=204)
def disconnect_model(connection_id: str, request: Request):
    if not request.app.state.connections.disconnect(
        request.cookies.get(SESSION_COOKIE), connection_id
    ):
        raise HTTPException(404, "Connection not found in this session.")


@router.post("/models/verify")
def verify_model(request: Request, model_id: str | None = None):
    model = (
        next((item for item in local_models(request) if item.model_id == model_id), None)
        if model_id
        else request.app.state.model
    )
    if model is None:
        raise HTTPException(409, "Configure a local image-capable model before verification.")
    try:
        return model.verify()
    except ModelError as exc:
        raise HTTPException(502, str(exc)) from exc


@router.get("/evaluations")
def list_evaluations(request: Request):
    store = request.app.state.store
    return [
        public_run(row) for row in store.rows(RUNS_SELECT + " ORDER BY r.created_at DESC LIMIT 50")
    ]


@router.post("/evaluations", status_code=202)
def create_evaluation(config: EvaluationConfig, request: Request):
    choices = remote_models(request) if config.connection_id else local_models(request)
    model = next(
        (
            item
            for item in choices
            if item.model_id == config.model_id
            and getattr(item, "connection_id", None) == config.connection_id
        ),
        None,
    )
    if model is None:
        raise HTTPException(404, "The selected model connection is unavailable.")
    info = model.info()
    if info["status"] != "verified":
        raise HTTPException(409, "Verify the model on an image before starting an evaluation.")
    dataset = get_dataset(request, config.dataset_id)
    pairs = eligible(dataset)[: config.max_samples]
    if not pairs:
        raise HTTPException(409, "The dataset has no eligible validated questions.")
    store, jobs = request.app.state.store, request.app.state.jobs
    if config.request_id:
        key = json.dumps(
            [
                str(config.request_id),
                dataset["id"],
                model.model_id,
                model.revision,
                info.get("provider"),
                config.max_samples,
            ]
        )
        run_id = str(uuid5(NAMESPACE_URL, key))
    else:
        run_id = str(uuid4())
    with request.app.state.submit_lock:
        previous = store.row("SELECT * FROM jobs WHERE target=? AND kind='evaluation'", (run_id,))
        if previous:
            return previous
        cloud = isinstance(model, CloudVisionModel)
        if cloud:
            try:
                model.reserve(len(pairs))
            except ModelError as exc:
                raise HTTPException(409, str(exc)) from exc
        try:
            return jobs.submit(
                "evaluation",
                run_id,
                len(pairs),
                lambda progress: evaluate_run(store, run_id, dataset, pairs, model, progress, info),
            )
        except JobError as exc:
            if cloud:
                model.restore(len(pairs))
            raise HTTPException(429, str(exc)) from exc


@router.get("/evaluations/compare")
def compare_runs(left_run_id: UUID, right_run_id: UUID, request: Request):
    if left_run_id == right_run_id:
        raise HTTPException(422, "Select two different evaluation runs.")
    store = request.app.state.store
    left, right = [run_detail(store, ident) for ident in (left_run_id, right_run_id)]
    left_ids, right_ids = [
        {row["question_id"] for row in run["responses"]} for run in (left, right)
    ]
    if (
        left["dataset_id"] != right["dataset_id"]
        or left["scorer_version"] != right["scorer_version"]
        or left_ids != right_ids
        or left["eligible"] != right["eligible"]
        or len(left_ids) != left["eligible"]
        or any(
            run["status"] != "completed"
            or run["inference"] is None
            or run["model"].get("status") != "verified"
            for run in (left, right)
        )
        or left["inference"]["prompt_version"] != right["inference"]["prompt_version"]
    ):
        raise HTTPException(
            409, "The two runs must use the same frozen questions, prompt protocol and scorer."
        )
    other = {row["question_id"]: row for row in right["responses"]}
    paired = [
        (row, other[row["question_id"]])
        for row in left["responses"]
        if row["status"] in SCORED and other[row["question_id"]]["status"] in SCORED
    ]
    count = len(paired)
    data = store.dataset(left["dataset_id"])
    return {
        "dataset_id": left["dataset_id"],
        "dataset_name": left["dataset_name"],
        "dataset_version": data["version"],
        "family": data["family"],
        "scorer_version": left["scorer_version"],
        "prompt_version": left["inference"]["prompt_version"],
        "question_ids": [row["question_id"] for row in left["responses"]],
        "paired_scored": count,
        "paired_accuracy": [
            rate(sum(pair[side]["status"] == "correct" for pair in paired), count)
            for side in (0, 1)
        ],
        "models": [
            {
                "run_id": run["id"],
                "model": run["model"],
                "inference": run["inference"],
                "metrics": run["metrics"],
                "by_category": run["by_category"],
                "unscored": run["eligible"] - run["metrics"]["scored"],
                "wrong_answers": [row for row in run["responses"] if row["status"] == "incorrect"],
            }
            for run in (left, right)
        ],
    }


@router.get("/evaluations/{run_id}")
def evaluation(run_id: UUID, request: Request):
    return run_detail(request.app.state.store, run_id)


@router.get("/dashboard")
def dashboard(request: Request):
    store = request.app.state.store
    counts = store.row(
        """SELECT (SELECT COUNT(*) FROM datasets) AS datasets, (SELECT COUNT(*) FROM scenes) AS images,
        (SELECT COALESCE(SUM(json_extract(document,'$.valid_questions')),0) FROM datasets) AS validated,
        (SELECT COUNT(*) FROM jobs WHERE kind='evaluation' AND status='completed') AS completed_runs,
        (SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')) AS active_jobs"""
    )
    counts["verified_models"] = sum(item["status"] == "verified" for item in models(request))
    latest = store.rows(RUNS_SELECT + " ORDER BY r.created_at DESC LIMIT 5")
    last_completed = next((r for r in latest if r["status"] == "completed"), None)
    return {
        "counts": counts,
        "datasets": store.datasets(5),
        "runs": [public_run(row) for row in latest],
        "latest_metrics": run_detail(store, last_completed["id"])["metrics"]
        if last_completed
        else None,
    }


def csv_safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/reports/{run_id}")
def report(run_id: UUID, request: Request, format: str = "json"):
    store = request.app.state.store
    run = run_detail(store, run_id)
    if run["status"] != "completed":
        raise HTTPException(409, "The evaluation must finish before it can be exported.")
    dataset = get_dataset(request, run["dataset_id"])
    run["dataset"] = {key: value for key, value in dataset.items() if key != "scenes"}
    run["methodology"] = {
        "inference": run["inference"],
        "accuracy": "Correct divided by scored answers.",
        "coverage": "Scored answers divided by eligible questions.",
        "reliability": "Provider replies divided by attempted provider requests.",
        "blind_spots": "Observed wrong-answer rates. Scene items are correlated.",
        "latency": "Measured local request latency in milliseconds.",
    }
    if format == "json":
        return JSONResponse(
            run,
            headers={
                "Content-Disposition": f'attachment; filename="pesduo-report-{run_id}.json"',
            },
        )
    if format != "csv":
        raise HTTPException(422, "Choose JSON or CSV.")
    output = io.StringIO(newline="")
    columns = [
        "question_id",
        "category",
        "difficulty",
        "question",
        "expected",
        "answer",
        "raw",
        "status",
        "latency_ms",
        "error",
    ]
    writer = csv.writer(output)
    writer.writerow(
        ["run_id", "dataset_id", "dataset_version", "model", "scorer_version", *columns]
    )
    for item in run["responses"]:
        writer.writerow(
            map(
                csv_safe,
                [
                    run_id,
                    dataset["id"],
                    dataset["version"],
                    run["model"]["id"],
                    run["scorer_version"],
                    *(item[column] for column in columns),
                ],
            )
        )
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="pesduo-report-{run_id}.csv"',
        },
    )
