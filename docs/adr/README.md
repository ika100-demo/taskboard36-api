# Architecture decision records

| ADR | Decision |
|---|---|
| [001](001-postgres-task-storage.md) | Tasks persist in Postgres via psycopg 3 with a sync connection pool; the service creates its schema with idempotent DDL under an advisory lock, with no migration tool until the first schema change |
