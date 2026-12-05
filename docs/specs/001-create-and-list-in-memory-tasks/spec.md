---
spec_id: 001-create-and-list-in-memory-tasks
title: Create and list in-memory tasks
status: done
priority: P1
shape: service-python
---

# 001 — Create and list in-memory tasks

## Problem

The Task API exists but holds no tasks yet: it only answers health and metrics. Clients of the taskboard have nowhere to record what needs doing or by when. This first feature lets a client create tasks with a title and an optional due date and read them back as a list, kept in memory so the API's shape can be tried out before any storage is chosen.

## Stories

As a taskboard user, I want to create a task with a title and, if I like, a due date, so that I can record what needs doing.

As a taskboard user, I want to list all tasks I created, so that I can see what is open and when it is due.

## Acceptance criteria

- **AC-001.1** Given the service is running, when a client sends `POST /tasks` with the JSON body `{"title": "Buy milk", "due_date": "2026-12-24"}`, then the response is `201` with a JSON object holding `id` (a UUID string), `title` `"Buy milk"` and `due_date` `"2026-12-24"`. (smoke)
- **AC-001.2** Given the service is running, when a client sends `POST /tasks` with the JSON body `{"title": "Call Anna"}`, then the response is `201` with a JSON object holding a UUID `id`, `title` `"Call Anna"` and `due_date` `null`.
- **AC-001.3** Given task A and then task B were created, when a client sends `GET /tasks`, then the response is `200` with a JSON array that contains A before B, each element holding the same `id`, `title` and `due_date` the create response returned. (smoke)
- ~~**AC-001.4**~~ superseded by AC-002.2 on 2026-12-05: Given no task was created since the service started, when a client sends `GET /tasks`, then the response is `200` with the empty JSON array `[]`.
- **AC-001.5** Given the service is running, when a client sends `POST /tasks` with a `title` that is missing, not a string, empty, only whitespace, or longer than 200 characters, then the response is `422` with an error body naming the field `title`, and a following `GET /tasks` lists no new task.
- **AC-001.6** Given the service is running, when a client sends `POST /tasks` with a `due_date` that is not a calendar date in the form `YYYY-MM-DD` (for example `"2026-02-30"`, `"24.12.2026"` or `"2026-12-24T10:00:00"`), then the response is `422` with an error body naming the field `due_date`, and a following `GET /tasks` lists no new task.
- ~~**AC-001.7**~~ superseded by AC-002.1 on 2026-12-05: Given tasks were created, when the service restarts, then `GET /tasks` returns `200` with `[]`, because tasks are kept in memory only.

## Non-goals

- Persistent storage; tasks are lost on restart and are not shared between replicas.
- Reading, updating, completing or deleting a single task.
- Filtering, sorting options, search or pagination of the list.
- Users, ownership or per-user task lists.
- Authentication or access control: anyone who can reach the service may create and list tasks, like `/health`.
- Due times or time zones; a due date is a plain calendar date.

## Assumptions

- **A1** Endpoints are `POST /tasks` (create) and `GET /tasks` (list) (other option: a versioned prefix such as `/api/v1/tasks`; affects AC-001.1 to AC-001.6).
- **A2** A task's `id` is a server-generated UUID string (other option: increasing integers; affects AC-001.1, AC-001.2, AC-001.3).
- **A3** A task has exactly the fields `id`, `title`, `due_date`; no creation timestamp is returned (other option: also return `created_at`; affects AC-001.1, AC-001.2, AC-001.3).
- **A4** The title must hold at least one non-whitespace character and at most 200 characters, and is stored exactly as sent (other option: trim surrounding whitespace, or a different maximum; affects AC-001.5).
- **A5** `due_date` is an ISO 8601 calendar date `YYYY-MM-DD`, optional, `null` when absent; dates in the past are accepted (other option: reject past dates, or accept a date-time; affects AC-001.2, AC-001.6).
- **A6** The list is returned in creation order, oldest first, always complete (other option: newest first, or ordered by due date; affects AC-001.3).
- **A7** Invalid input answers `422` with the framework's standard validation error body (other option: `400` with a custom error format; affects AC-001.5, AC-001.6).
- **A8** No cap on the number of tasks held in memory (other option: a cap such as 1000 tasks answered with `409`; affects new criterion).

## Open questions

- ~~Who may create and list tasks? (suggested: anyone who can reach the service, no authentication, like `/health`; other options: a shared API key in a header, or keep the endpoints unexposed until a user/auth spec exists; affects AC-001.1 to AC-001.6 and a new criterion for rejected access)~~ Answered 2026-12-05: anyone who can reach the service, with no authentication, like `/health`; recorded as a non-goal.

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-05 created
- 2026-12-05 priority P1 proposed: P1: normal bug or feature
- 2026-12-05 amended: open question on access answered (no authentication), folded into non-goals
- 2026-12-05 approved
- 2026-12-05 building
- 2026-12-05 done
- 2026-12-05 AC-001.7 superseded by AC-002.1
- 2026-12-05 AC-001.4 superseded by AC-002.2
