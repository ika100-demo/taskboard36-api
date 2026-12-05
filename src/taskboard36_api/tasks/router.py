"""HTTP routes for tasks."""

from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request

from ..db import StorageUnavailable
from .models import Task, TaskCreate
from .store import TaskStore

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["tasks"])

_UNAVAILABLE_DETAIL = "Task storage is unavailable"


def get_task_store(request: Request) -> TaskStore:
    store: TaskStore = request.app.state.task_store
    return store


StoreDep = Annotated[TaskStore, Depends(get_task_store)]


def _unavailable(exc: StorageUnavailable) -> HTTPException:
    logger.warning("task_storage_unavailable", error=type(exc).__name__)
    return HTTPException(status_code=503, detail=_UNAVAILABLE_DETAIL)


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: StoreDep) -> Task:
    """Create a task."""
    try:
        task = store.add(body)
    except StorageUnavailable as exc:
        raise _unavailable(exc) from exc
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: StoreDep) -> list[Task]:
    """List tasks in creation order."""
    try:
        return store.list()
    except StorageUnavailable as exc:
        raise _unavailable(exc) from exc
