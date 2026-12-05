"""Postgres-backed task store."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg

from ..db import Database
from .models import Task, TaskCreate

# Fixed key of the advisory lock that serializes schema creation across replicas.
_SCHEMA_LOCK_KEY = 700_002_001

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS tasks (
    seq        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id         uuid        NOT NULL UNIQUE,
    title      text        NOT NULL,
    due_date   date        NULL,
    created_at timestamptz NOT NULL DEFAULT now()
)
"""


def _create_schema(conn: psycopg.Connection[tuple[Any, ...]]) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
    conn.execute(_CREATE_TABLE)


class TaskStore:
    """Holds tasks in Postgres in creation order (server-side sequence)."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._schema_ready = False

    def ensure_schema(self) -> None:
        with self._db.connection() as conn:
            _create_schema(conn)
        self._schema_ready = True

    def add(self, data: TaskCreate) -> Task:
        if not self._schema_ready:
            self.ensure_schema()
        task_id = uuid.uuid4()
        with self._db.connection() as conn:
            row = conn.execute(
                "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)"
                " RETURNING id, title, due_date",
                (task_id, data.title, data.due_date),
            ).fetchone()
        if row is None:
            raise RuntimeError("INSERT ... RETURNING returned no row")
        return Task(id=str(row[0]), title=row[1], due_date=row[2])

    def list(self) -> list[Task]:
        if not self._schema_ready:
            self.ensure_schema()
        with self._db.connection() as conn:
            rows = conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()
        return [Task(id=str(r[0]), title=r[1], due_date=r[2]) for r in rows]

    def check_ready(self, timeout: float = 1.0) -> None:
        with self._db.connection(timeout=timeout) as conn:
            conn.execute("SET LOCAL statement_timeout = 1000")
            if not self._schema_ready:
                _create_schema(conn)
            conn.execute("SELECT 1")
        self._schema_ready = True
