# Verification — 002 Keep tasks in Postgres

**Result:** pass
**Commit:** dfbebb2 · **Base:** 5dbcb23 · **Trace:** 5/5 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_tasks_storage_acceptance.py::test_tasks_survive_restart` | `src/taskboard36_api/tasks/store.py:44-63`, `src/taskboard36_api/main.py:38-42` | closes the first app's pool, builds a new `create_app(url)` on the same database; asserts `200`, the exact list `[a, b, c]` (id, title, due_date incl. date / omitted / null) and the id order |
| AC-002.2 | met | `tests/test_tasks_storage_acceptance.py::test_missing_table_is_created`, `::test_missing_table_created_by_first_request` | `src/taskboard36_api/tasks/store.py:16-29,39-42,65-71` | drops the table, asserts `/ready` `200`, then `to_regclass('tasks')` is not null and `GET /tasks` is `200` `[]`; the second test covers creation on the first task request |
| AC-002.3 | met | `tests/test_tasks_storage_acceptance.py::test_task_created_on_one_instance_listed_on_other` | `src/taskboard36_api/main.py:41-42`, `src/taskboard36_api/tasks/store.py:62` | two apps with their own pools; list on the other instance equals the create response exactly, and the reverse direction too |
| AC-002.4 | met | `tests/test_tasks_storage_acceptance.py::test_unreachable_database_answers_503`, `::test_unreachable_url_answers_503`, `::test_contract_503_is_json_object` | `src/taskboard36_api/db.py:41-62`, `src/taskboard36_api/tasks/router.py:29-51` | asserts `503`, the exact body `{"detail": "Task storage is unavailable"}`, JSON content type and `< 5 s` for GET and a valid POST; after recovery the list is `[a]` only, so the failed POST stored nothing |
| AC-002.5 | met | `tests/test_tasks_storage_acceptance.py::test_ready_503_while_database_down_health_200`, `::test_ready_ok_with_database`, `::test_outage_and_recovery` | `src/taskboard36_api/main.py:48-60`, `src/taskboard36_api/tasks/store.py:65-71`, `src/taskboard36_api/db.py:41-52` | real cluster stopped: `/ready` `503`, `/health` `200`; after restart `/ready` polled to `200` (15 s) and `GET /tasks` equals `[a, b]` created before the outage |

## Non-goals

The spec lists no non-goals (the 001 non-goal "Persistent storage" is superseded by the system plan). No template-owned layout or recipe was changed: `devbox.json` only gains the `postgresql@16` package; no web UI code in this repo. ✔

## Deviations from the plan

All tasks t1-t4 are `done: true`. Files changed outside every task's `files`:

- `contract/001-persistent-tasks-in-postgres-and-task.json`: copy written by `/component:spec --from-plan`; acceptable.
- `docs/adr/001-postgres-task-storage.md`, `docs/adr/README.md`: the ADR design.md asks for; acceptable.
- `docs/backlog.md`: generated index (`cplat spec index`); acceptable.
- `docs/specs/001-create-and-list-in-memory-tasks/spec.md`: AC-001.4 and AC-001.7 struck through as superseded by AC-002.2 / AC-002.1 with changelog lines; matches the `(replaces ...)` markers; acceptable.
- `docs/specs/002-keep-tasks-in-postgres/*`: the spec, plan and design themselves; acceptable.
- `tests/conftest.py`, `tests/test_tasks_storage_acceptance.py`, `tests/test_tasks_regression_001.py` (renamed from the 001 acceptance file, AC-001.4/.7 tests removed): tester-owned per design.md "Testing"; acceptable.

## Contract

Matches `design.md` and the spec's contract: `503` body `{"detail": "Task storage is unavailable"}` on both task routes (`router.py:29-31`) and `/ready` (`main.py:59`); `/health` touches no database (`main.py:48-51`); `title` `min_length=1` for rule `string_too_short` (`tasks/models.py:17`); pool parameters and timeouts exactly as in design (`db.py:41-50`), `/ready` 1 s checkout plus `SET LOCAL statement_timeout = 1000` (`store.py:65-67`); table DDL equals design "Data" (`store.py:16-24`). ✔

## Mutation check (report only)

4 of 20 mutants tested in 90 s (time budget of 90 s, `--budget`); the score covers the tested ones.

2 of 4 mutants of the changed code were caught by the acceptance tests (50 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard36_api/db.py:25 return value → None`
- `src/taskboard36_api/db.py:43 0 → 1`
