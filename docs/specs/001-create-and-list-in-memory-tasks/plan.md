---
spec_id: 001-create-and-list-in-memory-tasks
shape: service-python
spec_hash: b05f7c07bc1d
summary: In-memory POST /tasks and GET /tasks with title and optional due date
tasks:
  - id: t1
    title: Add tasks subpackage (models, store, router) and mount it in main
    files: [src/taskboard36_api/tasks/__init__.py, src/taskboard36_api/tasks/models.py, src/taskboard36_api/tasks/store.py, src/taskboard36_api/tasks/router.py, src/taskboard36_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
---

# Plan — 001 Create and list in-memory tasks

One task: the models, store and router are each small, and none of their acceptance tests can pass until the router is mounted, so splitting them would only produce tasks whose checks cannot pass alone. Contract and signatures: [design.md](design.md).

## t1 — Add tasks subpackage (models, store, router) and mount it in main

**Files:** src/taskboard36_api/tasks/__init__.py, src/taskboard36_api/tasks/models.py, src/taskboard36_api/tasks/store.py, src/taskboard36_api/tasks/router.py, src/taskboard36_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** Clients can create tasks with `POST /tasks` and list them in creation order with `GET /tasks`, held in a per-process in-memory store that starts empty, with strict validation of `title` and `due_date` answered by FastAPI's standard `422` body, exactly as the contract in design.md states.

**Implementation notes:**
- `models.py`: `TaskCreate` with `title: StrictStr = Field(max_length=200)` and a `field_validator` rejecting a title with no non-whitespace character (do not strip the stored value); `due_date: date | None = None` with a `mode="before"` validator that accepts `None` or a `str` matching `^\d{4}-\d{2}-\d{2}$` that `date.fromisoformat` parses, and raises `ValueError` otherwise (so `loc` ends in `due_date`).
- `models.py`: `Task` response model with exactly `id: str`, `title: str`, `due_date: date | None`.
- `store.py`: `TaskStore` with `_tasks: list[Task]` and `_lock: threading.Lock`; `add(data) -> Task` builds `Task(id=str(uuid4()), ...)` and appends under the lock; `list() -> list[Task]` returns a copy under the lock.
- `router.py`: `get_task_store(request: Request) -> TaskStore` returning `request.app.state.task_store`; `APIRouter(tags=["tasks"])` with sync `def` handlers: `POST /tasks` (`status_code=201`, `response_model=Task`) and `GET /tasks` (`response_model=list[Task]`).
- `router.py`: log `task_created` with `task_id` via structlog on create; never log the title.
- `__init__.py`: export `router` and `TaskStore`.
- `main.py`: after creating `app`, set `app.state.task_store = TaskStore()` and `app.include_router(router)`; leave health, ready, ping and metrics unchanged.
- No new dependencies (FastAPI, Pydantic v2 and structlog are already in `pyproject.toml`); no new env vars, so `docs/env-vars.md` stays as is.
- Keep `devbox run quality` clean (mypy strict typing on all new signatures).

**Done when:** the acceptance tests for AC-001.1 to AC-001.7 pass under `devbox run test`, the existing health/metrics/tracing tests still pass, and `devbox run quality` is green.
