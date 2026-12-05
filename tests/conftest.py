"""Shared pytest fixtures.

Tests run against a real Postgres started once per session by pytest-postgresql
(`pg_ctl` from the devbox package `postgresql`). `DATABASE_URL` points at it before any test
touches the app, so the module-level `app`, the `client` fixture and the contract check use it.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Iterator
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from pytest_postgresql import factories

from taskboard36_api.main import app


def pg_ctl_path() -> str | None:
    """The `pg_ctl` on PATH (devbox); None leaves pytest-postgresql's default."""
    return shutil.which("pg_ctl")


def conninfo_of(proc: Any) -> str:
    """A libpq URI for the maintenance database `postgres` of a pytest-postgresql process."""
    auth = proc.user
    if getattr(proc, "password", None):
        auth = f"{proc.user}:{proc.password}"
    return f"postgresql://{auth}@{proc.host}:{proc.port}/postgres"


# Session cluster shared by all tests (replaces the plugin's default `postgresql_proc`).
postgresql_proc = factories.postgresql_proc(executable=pg_ctl_path())


@pytest.fixture(scope="session", autouse=True)
def database_url(postgresql_proc: Any) -> Iterator[str]:
    """Point DATABASE_URL at the session Postgres for the whole run."""
    url = conninfo_of(postgresql_proc)
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    yield url
    if previous is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = previous


@pytest.fixture(autouse=True)
def clean_tasks(database_url: str) -> None:
    """Start every test with no tasks (the table may not exist yet)."""
    with psycopg.connect(database_url, autocommit=True) as conn:
        exists = conn.execute("SELECT to_regclass('tasks')").fetchone()
        if exists and exists[0] is not None:
            conn.execute("TRUNCATE tasks")


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)


@pytest.fixture()
def make_client() -> Iterator[Callable[[str], TestClient]]:
    """Build a TestClient on a fresh `create_app(url)` instance; close its pool afterwards."""
    created: list[Any] = []

    def _make(url: str) -> TestClient:
        from taskboard36_api.main import create_app  # missing until the feature is built

        instance = create_app(url)
        created.append(instance)
        return TestClient(instance)

    yield _make
    for instance in created:
        instance.state.db.close()
