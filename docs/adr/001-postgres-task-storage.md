# ADR-001: Postgres task storage

**Status:** Proposed (2026-12-05)

## Context

Spec 002 keeps tasks across restarts and shares them between replicas. The system plan already provides a `postgres` resource (`DATABASE_URL`, `PG*`). The service needs a driver, a pool that survives outages without a restart, and a schema that exists without a separate migration step.

## Decision

Tasks persist in Postgres via psycopg 3 with a sync connection pool; the service creates its schema with idempotent DDL under an advisory lock, with no migration tool until the first schema change

## Consequences

- Replicas share one table; the first request or readiness probe creates it under an advisory lock, so concurrent starts are safe.
- No migration history exists: the first schema change must introduce a migration tool (Alembic) and baseline the existing `tasks` table.
- Tests need a local Postgres (`pytest-postgresql` with the devbox `postgresql` package). See design.md.
