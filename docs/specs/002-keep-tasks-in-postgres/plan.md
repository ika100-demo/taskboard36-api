---
spec_id: 002-keep-tasks-in-postgres
shape: service-python
spec_hash: fcdb1ad216a3
summary: Keep tasks in Postgres (psycopg pool, self-created schema, 503 and readiness on outage)
tasks:
  - id: t1
    title: Add psycopg and pytest-postgresql to the Python dependencies
    files: [pyproject.toml, uv.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t4
    title: Add the postgresql devbox package for the test session
    files: [devbox.json, devbox.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t2
    title: Add the Database module (lazy pool, env config, timeouts, StorageUnavailable)
    files: [src/taskboard36_api/db.py]
    covers: [AC-002.4, AC-002.5]
    parallel_safe: true
    depends_on: [t1]
    done: true
  - id: t3
    title: Back TaskStore with Postgres, answer 503, check the database in /ready
    files: [src/taskboard36_api/tasks/store.py, src/taskboard36_api/tasks/router.py, src/taskboard36_api/tasks/models.py, src/taskboard36_api/tasks/__init__.py, src/taskboard36_api/main.py, docs/env-vars.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5]
    parallel_safe: true
    depends_on: [t2]
    done: true
---

# Plan — 002 Keep tasks in Postgres

Three serial tasks: the packages first (the testers' fixtures import `pytest_postgresql` and the code imports `psycopg`), then the generic database module, then the store, routes and wiring that make the acceptance tests pass. The store, router and `main.py` stay in one task because none of the acceptance tests can pass until all three change together. Contract, signatures, timeouts and table: [design.md](design.md). No gitops change: the system plan already wires the `postgres` resource (`DATABASE_URL`, `PG*`) and 2 replicas, and the probes keep their paths.

## t1 — Add psycopg and pytest-postgresql to the Python dependencies

**Files:** pyproject.toml, uv.lock
**Covers:** none (packages only)
**Goal:** The runtime and test dependencies exist before the acceptance tests and the code that import them.

**Implementation notes:**
- `pyproject.toml` `dependencies`: add `psycopg[binary,pool]>=3.2` (pool `check_connection` and `min_size=0` need psycopg-pool 3.2+).
- `pyproject.toml` `[project.optional-dependencies].dev`: add `pytest-postgresql>=6.1`.
- Regenerate `uv.lock` through devbox (`devbox shell` then the repo's lock workflow; never `uv add`/`pip` outside devbox).
- `devbox run audit` stays green.

**Done when:** `devbox run ci` is green with the existing tests.

## t4 — Add the postgresql devbox package for the test session

**Files:** devbox.json, devbox.lock
**Covers:** none (packages only)
**Goal:** `initdb`/`pg_ctl` exist for the `pytest-postgresql` session locally and in CI.

**Implementation notes:**
- `devbox.json` `packages`: add `postgresql@16`; update `devbox.lock`. Touch only the `packages` list, not the template's recipes.

**Done when:** `pg_ctl --version` works inside `devbox shell` and `devbox run ci` is green.

## t2 — Add the Database module (lazy pool, env config, timeouts, StorageUnavailable)

**Files:** src/taskboard36_api/db.py
**Covers:** AC-002.4, AC-002.5
**Goal:** One small module owns the connection to Postgres: it reads the conninfo from the environment, opens the pool only on first use, applies the contract's timeouts, recovers after an outage without a restart, and reports any unreachable or too-slow database as `StorageUnavailable`.

**Implementation notes:**
- `StorageUnavailable(Exception)`; `conninfo_from_env() -> str` returns `os.environ.get("DATABASE_URL", "")` (empty lets libpq use `PG*`).
- `Database(conninfo: str | None = None)`: stores the argument; resolves `None` through `conninfo_from_env()` when the pool is first opened.
- Pool created and opened lazily under a `threading.Lock` with the exact parameters in design.md (`min_size=0`, `max_size=5`, `timeout=2.5`, `check=ConnectionPool.check_connection`, `reconnect_timeout=10.0`, `kwargs={"connect_timeout": 3, "options": "-c statement_timeout=2000"}`), `open=False` then `open(wait=False)`. Never connect at import or construction.
- `connection(timeout: float = 2.5)` context manager: `pool.connection(timeout=timeout)`; translate `psycopg.OperationalError` and `psycopg.InterfaceError` (includes `PoolTimeout`, refused connects, `QueryCanceled`) into `StorageUnavailable` (`raise ... from exc`), raised both at checkout and from inside the block. Let other `psycopg.Error` propagate.
- `close()`: closes the pool if opened; idempotent.
- Never log or include the conninfo in exception messages.
- Strict mypy typing; `bandit` clean.

**Done when:** `devbox run quality` and the existing tests pass; the AC-002.4/.5 acceptance tests pass only after t3.

## t3 — Back TaskStore with Postgres, answer 503, check the database in /ready

**Files:** src/taskboard36_api/tasks/store.py, src/taskboard36_api/tasks/router.py, src/taskboard36_api/tasks/models.py, src/taskboard36_api/tasks/__init__.py, src/taskboard36_api/main.py, docs/env-vars.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4, AC-002.5
**Goal:** Tasks are stored in and listed from the `tasks` table the service creates itself, shared by every instance on the same database and kept across restarts; an unreachable database answers `503` on the task routes and on `/ready` while `/health` stays `200`.

**Implementation notes:**
- `store.py`: replace the in-memory store with `TaskStore(db: Database)`: `ensure_schema()` (one transaction: `pg_advisory_xact_lock(<module constant>)` + the `CREATE TABLE IF NOT EXISTS tasks` of design.md "Data"; sets `_schema_ready`), `add()` (ensure schema once, `INSERT ... RETURNING id, title, due_date` with `uuid4()`, parameterized), `list()` (ensure schema once, `ORDER BY seq`), `check_ready(timeout=1.0)` (`SET LOCAL statement_timeout = 1000`, ensure schema if needed, `SELECT 1`). Return `Task` with `id=str(uuid)`.
- `router.py`: catch `StorageUnavailable` in both handlers, log `task_storage_unavailable` (warning, `error=<class name>`), raise `HTTPException(status_code=503, detail="Task storage is unavailable")`. Keep sync `def` handlers and the `task_created` log.
- `models.py`: `title: StrictStr = Field(min_length=1, max_length=200)`; keep the whitespace validator and the strict `due_date` validator unchanged (contract rule `string_too_short`).
- `__init__.py`: keep exporting `router` and `TaskStore`; update the module docstring.
- `main.py`: `create_app(database_url: str | None = None) -> FastAPI` builds the app as today (logging/tracing setup stays at module level, once), sets `app.state.db = Database(database_url)` and `app.state.task_store = TaskStore(app.state.db)`, a lifespan that closes the db on shutdown, and registers `/health`, `/ready`, `/ping`, `/metrics` and the tasks router. `app = create_app()` at module level.
- `main.py` `/ready`: sync handler calling `task_store.check_ready()`; `200 {"status": "ready"}`, or `JSONResponse(status_code=503, content={"detail": "Task storage is unavailable"})`. `/health` unchanged, no database access.
- `docs/env-vars.md`: new "Storage" section with `DATABASE_URL` and `PGHOST`/`PGPORT`/`PGDATABASE`/`PGUSER`/`PGPASSWORD` as in design.md "Contract", noting they come from the system's `postgres` resource and the timeouts (connect 3 s, statement 2 s, ready 1 s).
- Coverage stays at or above the 80 % gate.

**Done when:** the acceptance tests for AC-002.1 to AC-002.5, the updated spec-001 acceptance tests and `tests/test_contract.py` pass under `devbox run test` against the session Postgres, and `devbox run ci` is green.
