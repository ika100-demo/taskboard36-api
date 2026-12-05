# Design — 001 Create and list in-memory tasks

## Decisions

- Tasks live in a new subpackage `taskboard36_api/tasks/` (schemas, store, router) mounted on the existing `app` with `app.include_router(...)`; `main.py` keeps only wiring. This is the pattern later task features (read/update/delete, storage) extend.
- The store is one `TaskStore` instance held in `app.state.task_store` and reached by the router through a FastAPI dependency (`get_task_store`), not a module global. A process start creates a fresh empty store (AC-001.4, AC-001.7), and tests simulate a restart by assigning a new `TaskStore()` (see Testing). Swapping in persistent storage later replaces only the store class.
- `TaskStore` keeps a Python `list` guarded by a `threading.Lock`: the endpoints are sync (`def`), so FastAPI runs them in its thread pool and concurrent appends must not interleave. List order is insertion order (AC-001.3, A6). No cap (A8).
- Validation errors use FastAPI's standard `422` body (A7); no custom exception handler.
- `due_date` is validated strictly with a `mode="before"` validator: the input must be a JSON string matching `^\d{4}-\d{2}-\d{2}$` that `datetime.date.fromisoformat` accepts. Pydantic's lax `date` type alone would also accept `"2026-12-24T00:00:00"` and Unix timestamps, which A5/AC-001.6 exclude.
- `title` is `StrictStr` (no coercion of numbers/bools, AC-001.5), `max_length=200`, plus a validator rejecting strings with no non-whitespace character; the stored value is exactly as sent (A4).
- Unknown extra request fields are ignored (Pydantic default); the response carries exactly `id`, `title`, `due_date` (A3).
- No ADR: the in-memory store is explicitly temporary (spec non-goal) and the router subpackage follows FastAPI convention; nothing here outlives the feature as a cross-cutting choice.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard36_api/tasks/__init__.py` | exports `router`, `TaskStore` | new |
| `src/taskboard36_api/tasks/models.py` | `TaskCreate` (request, validation), `Task` (response) | new |
| `src/taskboard36_api/tasks/store.py` | `TaskStore`: thread-safe in-memory, insertion-ordered | new |
| `src/taskboard36_api/tasks/router.py` | `APIRouter` with `POST /tasks`, `GET /tasks`; `get_task_store` dependency | new |
| `src/taskboard36_api/main.py` | sets `app.state.task_store = TaskStore()`, includes the router | changed |

Signatures (no production code):

```python
# models.py
class TaskCreate(BaseModel):
    title: StrictStr = Field(max_length=200)        # + validator: title.strip() != ""
    due_date: date | None = None                    # + mode="before" validator: None or str matching ^\d{4}-\d{2}-\d{2}$ and fromisoformat-valid

class Task(BaseModel):
    id: str            # str(uuid4())
    title: str
    due_date: date | None   # serialised as "YYYY-MM-DD" or null

# store.py
class TaskStore:
    def add(self, data: TaskCreate) -> Task: ...    # generates id, appends under lock
    def list(self) -> list[Task]: ...               # copy, insertion order

# router.py
def get_task_store(request: Request) -> TaskStore:  # returns request.app.state.task_store
router = APIRouter(tags=["tasks"])
@router.post("/tasks", status_code=201, response_model=Task)
@router.get("/tasks", response_model=list[Task])
```

`POST /tasks` logs one structlog event `task_created` with `task_id` (not the title, which is user content).

## Contract

`POST /tasks` — request body JSON:

| Field | Type | Rule |
|---|---|---|
| `title` | string | required; JSON string (no coercion); at least one non-whitespace character; at most 200 characters; stored exactly as sent |
| `due_date` | string \| null | optional, default `null`; exactly `YYYY-MM-DD` and a real calendar date; past dates accepted |

- `201 Created`, `Content-Type: application/json`, body `{"id": "<uuid4 string>", "title": "<as sent>", "due_date": "YYYY-MM-DD" | null}` (AC-001.1, AC-001.2).
- `422 Unprocessable Entity` on invalid input, FastAPI standard body (AC-001.5, AC-001.6):

  ```json
  {"detail": [{"type": "<error type>", "loc": ["body", "title"], "msg": "<message>", "input": <value>}]}
  ```

  The offending field is the last element of `loc` (`"title"` or `"due_date"`); a missing `title` has `"type": "missing"` and `loc` `["body", "title"]`. When both fields are invalid, `detail` holds an entry for each. A body that is not a JSON object also answers `422` (with `loc` starting `["body"]`). Nothing is stored on `422`.

`GET /tasks` — no parameters.

- `200 OK`, body a JSON array of task objects (same shape as the `201` body), oldest first, complete; `[]` when none exist (AC-001.3, AC-001.4).

No authentication on either endpoint (spec non-goal). No new environment variables, ports or probes.

## Data

In memory only: `TaskStore._tasks: list[Task]` plus `_lock: threading.Lock`, one instance per process in `app.state.task_store`. Lost on restart, not shared between replicas (AC-001.7, non-goal).

## Testing

- Unit/acceptance tests use the existing `client` fixture (`TestClient(app)` on the module-level `app`). Because `app` is shared across tests, a test that needs a known state (AC-001.4, AC-001.7, and the "no new task" checks of AC-001.5/.6) first assigns `app.state.task_store = TaskStore()` (import `from taskboard36_api.tasks import TaskStore`). Assigning a fresh store is the in-process equivalent of a restart (AC-001.7).
- Smoke tests (AC-001.1, AC-001.3) run against a shared deployed instance: they create `smoke-<uuid>` titled tasks, are marked `@pytest.mark.smoke` and `@pytest.mark.writes`, and assert A before B among their own tasks only (other tasks may be present).
