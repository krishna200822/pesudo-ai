import base64
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from hmac import compare_digest
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import VERSION
from .connections import Sessions, extra_models, provider_limit
from .datasets import router as dataset_router
from .evaluations import router as evaluation_router
from .jobs import Jobs
from .labs import router as lab_router
from .model import VisionModel
from .store import Store
from .workspace import own_workspace

ROOT = Path(__file__).resolve().parent.parent
HOSTS = ["127.0.0.1", "localhost"]


def create_app(data_dir: Path | None = None, frontend_dir: Path | None = None):
    root = data_dir if data_dir is not None else Path(os.environ.get("PESDUO_DATA", ROOT / "var"))
    web = frontend_dir if frontend_dir is not None else ROOT / "frontend" / "dist"
    public_host = os.environ.get("PESDUO_PUBLIC_HOST", "").strip().lower()
    password = os.environ.get("PESDUO_DEMO_PASSWORD", "")
    if public_host and (
        not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", public_host) or len(password) < 16
    ):
        raise ValueError(
            "Hosted mode requires a hostname and a demo password of at least 16 characters."
        )

    @asynccontextmanager
    async def lifespan(app):
        with own_workspace(root):
            app.state.store = Store(root)
            app.state.model = VisionModel.from_env()
            app.state.extra_models = extra_models()
            if app.state.model and app.state.model.model_id in app.state.extra_models:
                raise ValueError("The baseline and additional local model IDs must be distinct.")
            app.state.connections = Sessions()
            app.state.provider_limit = provider_limit()
            app.state.submit_lock = Lock()
            app.state.jobs = Jobs(app.state.store)
            try:
                yield
            finally:
                app.state.jobs.close()

    app = FastAPI(
        title="Pesduo AI", version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[public_host] if public_host else HOSTS)

    @app.middleware("http")
    async def local_request(request: Request, call_next):
        request.state.correlation_id = str(uuid4())
        origin = request.headers.get("origin")
        if public_host and request.url.scheme != "https":
            response = fail(request, 403, "https_required", "Open the hosted demo over HTTPS.")
        elif (
            public_host
            and request.url.hostname == public_host
            and not authenticated(request, password)
        ):
            response = fail(
                request, 401, "authentication_required", "Enter the demo access password."
            )
            response.headers["WWW-Authenticate"] = 'Basic realm="Pesduo demo", charset="UTF-8"'
        elif request.method not in {"GET", "HEAD", "OPTIONS"} and (
            request.headers.get("sec-fetch-site") == "cross-site"
            or (origin is not None and origin != str(request.base_url).rstrip("/"))
        ):
            response = fail(
                request, 403, "origin_rejected", "Open Pesduo directly in this browser."
            )
        else:
            response = await call_next(request)
        response.headers["X-Correlation-ID"] = request.state.correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        details = [
            {"field": ".".join(map(str, issue["loc"])), "message": issue["msg"]}
            for issue in exc.errors()
        ]
        return fail(request, 422, "invalid_input", "Check the submitted inputs.", details)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return fail(request, exc.status_code, "request_failed", str(exc.detail))

    @app.get("/api/v1/health")
    def health():
        return {
            "status": "ready",
            "version": VERSION,
            "scope": "private HTTPS demo" if public_host else "single-user local",
        }

    @app.get("/api/v1/ready")
    def ready(request: Request):
        try:
            request.app.state.store.row("SELECT 1")
        except (OSError, sqlite3.Error) as exc:
            raise HTTPException(503, "The local database is unavailable.") from exc
        return {"database": "available"}

    @app.get("/api/v1/jobs/{job_id}")
    def job(job_id: UUID, request: Request):
        result = request.app.state.jobs.get(str(job_id))
        if not result:
            raise HTTPException(404, "Job not found.")
        return result

    app.include_router(dataset_router)
    app.include_router(evaluation_router)
    app.include_router(lab_router)
    if (web / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=web / "assets"), name="frontend-assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "API route not found.")
        if (web / "index.html").is_file():
            return FileResponse(web / "index.html")
        raise HTTPException(503, "Build the frontend before opening the Pesduo workspace.")

    return app


def authenticated(request, password):
    header = request.headers.get("authorization", "")
    if not header.startswith("Basic ") or len(header) > 2048:
        return False
    try:
        value = base64.b64decode(header[6:], validate=True)
    except ValueError:
        return False
    return compare_digest(value, b"demo:" + password.encode())


def fail(request, status, code, message, details=None):
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "correlation_id": request.state.correlation_id,
            }
        },
    )


app = create_app()
