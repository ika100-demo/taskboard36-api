---
spec_id: 002-keep-tasks-in-postgres
title: Keep tasks in Postgres
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard36-gitops:001-persistent-tasks-in-postgres-and-task
---

# 002 — Keep tasks in Postgres

## Problem

The Task API keeps tasks in memory only: every restart or redeploy of the API loses all tasks, and two running instances would each hold a different list. Nobody can rely on the taskboard to remember anything. The web UI exists but shows no tasks, so the only way to see or add tasks today is to call the API by hand. This feature keeps tasks in a Postgres database so they survive restarts, and gives people a page in the web UI to see the task list and add tasks.

## System context

Slice of the system plan `001-persistent-tasks-in-postgres-and-task` in `ika100-demo/taskboard36-gitops` for `taskboard36-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given tasks were created through `POST /tasks`, when every instance of the Task API is restarted or redeployed, then `GET /tasks` returns `200` with the same tasks, in the same order, each with the same `id`, `title` and `due_date` the create response returned.
- **AC-001.2** Given the Task API runs with 2 instances, when a task is created through one instance, then a following `GET /tasks` lists that task whichever instance answers.
- **AC-001.7** Given the Task API cannot reach its database, when a client sends `GET /tasks` or `POST /tasks`, then the response is `503` with an error body, no task is created, and `/ready` answers with a non-`200` status until the database is reachable again; once it is, the tasks created before the outage are listed again.

### Contract

Base URL of the Task API inside the cluster: `http://taskboard36-api:8080` (the web reads it from `TASK_API_URL`). All bodies are JSON (`Content-Type: application/json`). No authentication (non-goal of the spec).

### `GET /tasks`

- `200` with a JSON array of tasks in creation order, oldest first, complete (no paging, no cap). Each task: `{"id": "<uuid string>", "title": "<string>", "due_date": "YYYY-MM-DD" | null}`. No other fields.
- `503` with `{"detail": "Task storage is unavailable"}` when the database cannot be reached.

### `POST /tasks`

- Request: `{"title": "<string>", "due_date": "YYYY-MM-DD" | null}`. `due_date` may be omitted or `null`; the web always sends it, `null` when the date field is empty.
- `201` with the created task (same shape as a list element); it is the last element of a following `GET /tasks`.
- `422` validation error, FastAPI's standard body (see Errors).
- `503` with `{"detail": "Task storage is unavailable"}` when the database cannot be reached; nothing is stored.

### `GET /ready`, `GET /health`

- `/health`: `200` while the process runs, independent of the database.
- `/ready`: `200` `{"status": "ready"}` when a `SELECT 1` on the database succeeds within 1 second, else `503`. Kubernetes keeps a non-ready pod out of the Service.

### Rules

```yaml
rules:
  - id: missing
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    provider: taskboard36-api
    consumers: [taskboard36-web]
  - id: string_too_short
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    provider: taskboard36-api
    consumers: [taskboard36-web]
  - id: string_too_long
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    provider: taskboard36-api
    consumers: [taskboard36-web]
```

The rule ids are the pydantic error `type` the API reports for each violation, because the error body's `rule` key is `type`.

Rules no tool checks:

- `title` must hold at least one non-whitespace character; a whitespace-only title is rejected with `422`, `type` `value_error`, `loc` ending in `title`. The web rejects it before sending, with the same message as the length rules.
- `title` is stored exactly as sent (no trimming).
- `due_date` is a calendar date `YYYY-MM-DD` or `null`; anything else is `422` with `loc` ending in `due_date`. The web sends only what its date input yields (`YYYY-MM-DD`) or `null`.
- The web shows `Enter a title of 1 to 200 characters` at the title field for every title it rejects before sending.

### Errors

```yaml
errors:
  status: 422
  body:
    list: detail
    field: loc
    rule: type
    message: msg
  unlisted:
    message: "The task could not be saved. Please try again."
```

A `422` body is `{"detail": [{"type": "<rule id>", "loc": ["body", "<field>"], "msg": "<text>", "input": ...}]}`. `loc` is a path; the field is its last element (a consumer also accepts `loc` given as the plain field name). When the API does answer `422` on submit, the web shows the `msg` of each entry at the field its `loc` names and keeps the entered values.

The `503` body is a single object `{"detail": "Task storage is unavailable"}`; its text is not shown.

Responses the contract does not list (any other status, a body that is not JSON, a connection error or a timeout): on `POST /tasks` the web shows the form message `The task could not be saved. Please try again.` and keeps the entered values; `503` is treated the same way. On `GET /tasks` (page load) any answer but `200` with an array shows `Tasks could not be loaded. Please try again later.` in place of the list, and the add-task form stays usable.

### Timeouts

- web to API `GET /tasks`: 5 seconds total; no retry. On timeout or a refused connection the start page shows `Tasks could not be loaded. Please try again later.` and still renders (status `200`, no error page).
- web to API `POST /tasks`: 5 seconds total; never retried automatically (a retry could create the task twice). On timeout or refusal the form shows `The task could not be saved. Please try again.` and keeps the values; the person may submit again.
- API to Postgres: connect timeout 3 seconds, statement timeout 2 seconds, so a task request answers `503` within 5 seconds when the database is down or slow. The API does not exit when the database is down; it keeps answering `/health` with `200` and `/ready` with `503`, and serves again once a connection succeeds (the pool reconnects; no restart needed).
- API `/ready` database check: 1 second.

### Contract rules

Copy: `contract/001-persistent-tasks-in-postgres-and-task.json`, from plan `001-persistent-tasks-in-postgres-and-task` at `ika100-demo/taskboard36-gitops@6fc6c92`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Role |
|---|---|---|---|---|---|---|
| missing | POST /tasks | title | required | True | 422 | provider |
| string_too_long | POST /tasks | title | max_length | 200 | 422 | provider |
| string_too_short | POST /tasks | title | min_length | 1 | 422 | provider |

Errors: status 422; body `detail[]` of objects with `loc`, `type`, `msg`; responses the contract does not list: show "The task could not be saved. Please try again.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`
- replicas `2` in `dev`

### Notes for this repo

The system spec supersedes the non-goal "Persistent storage" of spec 001-create-and-list-in-memory-tasks: drop it
from the new spec's non-goals. The request and response contract of POST /tasks and GET /tasks is unchanged except
the 503 and the rule ids of the 422 named in the plan's contract (title gets an explicit min_length 1 so an empty
title reports `string_too_short`). Config from DATABASE_URL / PG* injected by the postgres resource.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given tasks were created through `POST /tasks`, when the service is stopped and started again against the same database (`DATABASE_URL`), then `GET /tasks` returns `200` with the same tasks in creation order, oldest first, each with the `id`, `title` and `due_date` its create response returned (system AC-001.1) (replaces AC-001.7)
- **AC-002.2** Given the service starts against a database without the task table, when it becomes ready, then it has created the table itself, and while the database holds no task `GET /tasks` returns `200` with `[]` (system AC-001.1) (replaces AC-001.4)
- **AC-002.3** Given two instances of the service use the same database, when a task is created through `POST /tasks` on one instance, then a following `GET /tasks` on the other instance lists it with the same `id`, `title` and `due_date` (system AC-001.2)
- **AC-002.4** Given the database is unreachable, when a client sends `GET /tasks` or a valid `POST /tasks`, then the response is `503` with the JSON body `{"detail": "Task storage is unavailable"}` within 5 seconds, and no task is created (system AC-001.7)
- **AC-002.5** Given the database is unreachable, when `/ready` is called, then it answers `503` while `/health` still answers `200`; once the database is reachable again, `/ready` answers `200` and `GET /tasks` lists the tasks created before the outage (system AC-001.7)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-05 created from the system plan, with its criteria (spec 147)
- 2026-12-05 approved
- 2026-12-05 building
- 2026-12-05 done
