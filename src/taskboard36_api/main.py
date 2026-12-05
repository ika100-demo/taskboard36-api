"""FastAPI entry point for taskboard36-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .db import Database, StorageUnavailable
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import TaskStore
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()


class HealthResponse(BaseModel):
    status: str


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    app.state.db.close()


def create_app(database_url: str | None = None) -> FastAPI:
    """Build a complete app with its own database pool and task store."""
    app = FastAPI(title="taskboard36-api", version=__version__, lifespan=_lifespan)
    app.state.db = Database(database_url)
    app.state.task_store = TaskStore(app.state.db)
    app.include_router(tasks_router)
    app.add_middleware(MetricsMiddleware)
    if tracing_enabled():
        FastAPIInstrumentor.instrument_app(app)

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Liveness probe — returns 200 as long as the process is responding."""
        return HealthResponse(status="ok")

    @app.get("/ready", response_model=HealthResponse)
    def ready(request: Request) -> HealthResponse | JSONResponse:
        """Readiness probe — 200 when the task storage answers."""
        try:
            request.app.state.task_store.check_ready()
        except StorageUnavailable:
            return JSONResponse(status_code=503, content={"detail": "Task storage is unavailable"})
        return HealthResponse(status="ready")

    @app.get("/ping")
    def ping() -> dict[str, str]:
        """Simple ping endpoint."""
        return {"pong": "taskboard36-api"}

    @app.get("/metrics")
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
