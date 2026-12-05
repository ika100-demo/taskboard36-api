# Verification — 001 Create and list in-memory tasks

**Result:** pass
**Commit:** d631d52 · **Base:** c7cab44 · **Trace:** 7/7 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks_acceptance.py::test_create_task_with_due_date`; smoke `tests/test_smoke_tasks.py::test_smoke_create_task` | `src/taskboard36_api/tasks/router.py:26-30`, `src/taskboard36_api/tasks/store.py:18-22`, `src/taskboard36_api/tasks/models.py:28-37` | asserts 201, `id` round-trips through `uuid.UUID`, title `"Buy milk"`, due_date `"2026-12-24"` |
| AC-001.2 | met | `tests/test_tasks_acceptance.py::test_create_task_without_due_date` | `src/taskboard36_api/tasks/models.py:18,30-31`, `src/taskboard36_api/tasks/store.py:19` | asserts 201, UUID id, title `"Call Anna"`, `due_date is None` |
| AC-001.3 | met | `tests/test_tasks_acceptance.py::test_list_tasks_in_creation_order`; smoke `tests/test_smoke_tasks.py::test_smoke_list_tasks_in_creation_order` | `src/taskboard36_api/tasks/router.py:34-37`, `src/taskboard36_api/tasks/store.py:24-26` | asserts 200 and listing `== [a, b]` (same id, title, due_date as the create responses, A before B) |
| AC-001.4 | met | `tests/test_tasks_acceptance.py::test_list_is_empty_without_tasks` | `src/taskboard36_api/main.py:25`, `src/taskboard36_api/tasks/store.py:14-16` | fresh store per process start; test asserts 200 and `[]` |
| AC-001.5 | met | `tests/test_tasks_acceptance.py::test_invalid_title_rejected` (missing, number, bool, null, empty, whitespace, 201 chars); `::test_title_of_200_chars_accepted` (boundary) | `src/taskboard36_api/tasks/models.py:17,20-25` | each case asserts 422, `title` as last `loc` element, and a following GET returns `[]` |
| AC-001.6 | met | `tests/test_tasks_acceptance.py::test_invalid_due_date_rejected` (`2026-02-30`, `24.12.2026`, `2026-12-24T10:00:00`) | `src/taskboard36_api/tasks/models.py:11,28-37` | each case asserts 422, `due_date` in error locs, and a following GET returns `[]` |
| AC-001.7 | met | `tests/test_tasks_acceptance.py::test_list_empty_after_restart` | `src/taskboard36_api/main.py:25`, `src/taskboard36_api/tasks/store.py:14-16` | restart simulated by assigning a new `TaskStore()`, as design.md (Testing) specifies; code creates the store only at module import, so a real process restart starts empty |

## Non-goals

No persistent storage, no single-task read/update/delete, no filtering/sorting/pagination, no users or ownership, no authentication, no due times or time zones were added. No template-owned layout or existing endpoint (health, ready, ping, metrics) changed: `main.py` only gains the store and router wiring (lines 16-17, 25-26). ✔

## Deviations from the plan

- None. All changed source files are in task t1's `files`; t1 is `done: true`. Test files and spec docs are outside task `files` by convention (acceptance tests, smoke tests, design/plan); acceptable.
- Smoke tests carry two `noqa: S310` (urllib with a configured base URL) in `tests/test_smoke_tasks.py:14,17`; not acceptance tests, false positives (URL comes from `SMOKE_BASE_URL`); acceptable.

## Contract

Matches `design.md`: request fields and rules (StrictStr title, max 200, non-blank, stored as sent; strict `YYYY-MM-DD` due_date, optional), `201` body with exactly `id`, `title`, `due_date`, standard FastAPI `422` body, `GET /tasks` oldest-first array. No `contract/` copy exists in the repo, so no provider contract cases apply. ✔

## Mutation check (report only)

13 of 14 mutants of the changed code were caught by the acceptance tests (93 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard36_api/tasks/models.py:32 or → and`
