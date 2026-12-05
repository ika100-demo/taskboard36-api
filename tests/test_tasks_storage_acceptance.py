"""Acceptance tests for spec 002: tasks are kept in Postgres."""

from __future__ import annotations

import shutil
import socket
import time
import uuid
from collections.abc import Callable
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from pytest_postgresql import factories

UNAVAILABLE = {"detail": "Task storage is unavailable"}
UNREACHABLE_URL = "postgresql://u@127.0.0.1:1/x"

MakeClient = Callable[[str], TestClient]


def pg_ctl_path() -> str | None:
    """The `pg_ctl` on PATH (devbox); None leaves pytest-postgresql's default."""
    return shutil.which("pg_ctl")


def conninfo_of(proc: Any) -> str:
    """A libpq URI for the database `postgres` of a pytest-postgresql process."""
    auth = proc.user
    if getattr(proc, "password", None):
        auth = f"{proc.user}:{proc.password}"
    return f"postgresql://{auth}@{proc.host}:{proc.port}/postgres"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


# A cluster of its own, so that stopping it does not disturb the other tests.
outage_proc = factories.postgresql_proc(executable=pg_ctl_path(), port=_free_port())


@pytest.fixture
def clean_outage_tasks(outage_proc: Any) -> None:
    """Empty `tasks` on the shared outage cluster; the table may not exist yet."""
    with psycopg.connect(conninfo_of(outage_proc), autocommit=True) as conn:
        if conn.execute("SELECT to_regclass('tasks')").fetchone() == (None,):
            return
        conn.execute("TRUNCATE tasks")


def _wait_ready(client: TestClient) -> None:
    deadline = time.monotonic() + 15
    status = 0
    while time.monotonic() < deadline:
        status = client.get("/ready").status_code
        if status == 200:
            break
        time.sleep(0.5)
    assert status == 200


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4()}"


def test_tasks_survive_restart(make_client: MakeClient, database_url: str) -> None:  # AC-002.1
    first = make_client(database_url)
    a = first.post("/tasks", json={"title": _unique("a"), "due_date": "2026-12-24"}).json()
    b = first.post("/tasks", json={"title": _unique("b")}).json()
    c = first.post("/tasks", json={"title": _unique("c"), "due_date": None}).json()
    before = first.get("/tasks").json()
    assert before == [a, b, c]

    first.app.state.db.close()  # type: ignore[attr-defined]  # stop the service
    second = make_client(database_url)  # start it again, same database

    response = second.get("/tasks")
    assert response.status_code == 200
    assert response.json() == [a, b, c]
    assert [t["id"] for t in response.json()] == [a["id"], b["id"], c["id"]]


def test_missing_table_is_created(make_client: MakeClient, database_url: str) -> None:  # AC-002.2
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")

    with make_client(database_url) as client:  # runs the lifespan, if any
        assert client.get("/ready").status_code == 200

        with psycopg.connect(database_url) as conn:
            row = conn.execute("SELECT to_regclass('tasks')").fetchone()
        assert row is not None
        assert row[0] is not None

        response = client.get("/tasks")
        assert response.status_code == 200
        assert response.json() == []


def test_missing_table_created_by_first_request(
    make_client: MakeClient, database_url: str
) -> None:  # AC-002.2
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")

    client = make_client(database_url)
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []
    created = client.post("/tasks", json={"title": _unique("t")})
    assert created.status_code == 201


def test_task_created_on_one_instance_listed_on_other(
    make_client: MakeClient, database_url: str
) -> None:  # AC-002.3
    one = make_client(database_url)
    other = make_client(database_url)
    created = one.post("/tasks", json={"title": _unique("t"), "due_date": "2026-12-24"})
    assert created.status_code == 201

    listing = other.get("/tasks")
    assert listing.status_code == 200
    assert listing.json() == [created.json()]

    second = other.post("/tasks", json={"title": _unique("u")}).json()
    assert one.get("/tasks").json() == [created.json(), second]


@pytest.mark.usefixtures("clean_outage_tasks")
def test_unreachable_database_answers_503(  # AC-002.4
    make_client: MakeClient, outage_proc: Any
) -> None:
    client = make_client(conninfo_of(outage_proc))
    a = client.post("/tasks", json={"title": _unique("a")}).json()

    outage_proc.stop()
    try:
        started = time.monotonic()
        listing = client.get("/tasks")
        assert time.monotonic() - started < 5
        assert listing.status_code == 503
        assert listing.json() == UNAVAILABLE

        started = time.monotonic()
        created = client.post("/tasks", json={"title": _unique("t"), "due_date": "2026-12-24"})
        assert time.monotonic() - started < 5
        assert created.status_code == 503
        assert created.json() == UNAVAILABLE
    finally:
        outage_proc.start()

    _wait_ready(client)
    # the failed POST created nothing in the database that was down
    assert client.get("/tasks").json() == [a]


def test_unreachable_url_answers_503(make_client: MakeClient) -> None:  # AC-002.4
    down = make_client(UNREACHABLE_URL)
    for response in (down.get("/tasks"), down.post("/tasks", json={"title": _unique("t")})):
        assert response.status_code == 503
        assert response.json() == UNAVAILABLE


def test_ready_503_while_database_down_health_200(make_client: MakeClient) -> None:  # AC-002.5
    down = make_client(UNREACHABLE_URL)
    ready = down.get("/ready")
    assert ready.status_code == 503
    assert down.get("/health").status_code == 200


def test_ready_ok_with_database(make_client: MakeClient, database_url: str) -> None:  # AC-002.5
    client = make_client(database_url)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


@pytest.mark.usefixtures("clean_outage_tasks")
def test_outage_and_recovery(make_client: MakeClient, outage_proc: Any) -> None:  # AC-002.5
    url = conninfo_of(outage_proc)
    client = make_client(url)
    a = client.post("/tasks", json={"title": _unique("a"), "due_date": "2026-12-24"}).json()
    b = client.post("/tasks", json={"title": _unique("b")}).json()
    assert client.get("/ready").status_code == 200

    outage_proc.stop()
    try:
        started = time.monotonic()
        ready = client.get("/ready")
        assert ready.status_code == 503
        assert time.monotonic() - started < 5
        assert client.get("/health").status_code == 200
        for send in (
            lambda: client.get("/tasks"),
            lambda: client.post("/tasks", json={"title": _unique("lost")}),
        ):
            started = time.monotonic()
            response = send()
            assert time.monotonic() - started < 5
            assert response.status_code == 503
            assert response.json() == UNAVAILABLE
    finally:
        outage_proc.start()

    _wait_ready(client)

    listing = client.get("/tasks")
    assert listing.status_code == 200
    assert listing.json() == [a, b]


@pytest.mark.parametrize("path", ["/tasks"])
def test_contract_503_is_json_object(make_client: MakeClient, path: str) -> None:  # AC-002.4
    response = make_client(UNREACHABLE_URL).get(path)
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == UNAVAILABLE
