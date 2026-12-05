"""Acceptance tests for spec 001: create and list in-memory tasks."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from taskboard36_api.main import app


def _reset_store() -> None:
    """Assign a fresh store: the in-process equivalent of a restart."""
    from taskboard36_api.tasks import TaskStore

    app.state.task_store = TaskStore()


def _error_fields(response) -> list[str]:  # type: ignore[no-untyped-def]
    return [entry["loc"][-1] for entry in response.json()["detail"]]


def _assert_uuid(value: object) -> None:
    assert isinstance(value, str)
    assert str(uuid.UUID(value)) == value


def test_create_task_with_due_date(client: TestClient) -> None:  # AC-001.1
    _reset_store()
    response = client.post("/tasks", json={"title": "Buy milk", "due_date": "2026-12-24"})
    assert response.status_code == 201
    body = response.json()
    _assert_uuid(body["id"])
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2026-12-24"


def test_create_task_without_due_date(client: TestClient) -> None:  # AC-001.2
    _reset_store()
    response = client.post("/tasks", json={"title": "Call Anna"})
    assert response.status_code == 201
    body = response.json()
    _assert_uuid(body["id"])
    assert body["title"] == "Call Anna"
    assert body["due_date"] is None


def test_list_tasks_in_creation_order(client: TestClient) -> None:  # AC-001.3
    _reset_store()
    a = client.post("/tasks", json={"title": "A", "due_date": "2026-12-24"}).json()
    b = client.post("/tasks", json={"title": "B"}).json()
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == [a, b]
    assert [t["id"] for t in response.json()] == [a["id"], b["id"]]


def test_list_is_empty_without_tasks(client: TestClient) -> None:  # AC-001.4
    _reset_store()
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": 123},
        {"title": True},
        {"title": None},
        {"title": ""},
        {"title": "   \t\n"},
        {"title": "x" * 201},
    ],
    ids=["missing", "number", "bool", "null", "empty", "whitespace", "too-long"],
)
def test_invalid_title_rejected(client: TestClient, body: dict) -> None:  # AC-001.5
    _reset_store()
    response = client.post("/tasks", json=body)
    assert response.status_code == 422
    assert "title" in _error_fields(response)
    listing = client.get("/tasks")
    assert listing.status_code == 200
    assert listing.json() == []


def test_title_of_200_chars_accepted(client: TestClient) -> None:  # AC-001.5
    _reset_store()
    response = client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201
    assert response.json()["title"] == "x" * 200


@pytest.mark.parametrize(
    "due_date",
    ["2026-02-30", "24.12.2026", "2026-12-24T10:00:00"],
)
def test_invalid_due_date_rejected(client: TestClient, due_date: str) -> None:  # AC-001.6
    _reset_store()
    response = client.post("/tasks", json={"title": "Buy milk", "due_date": due_date})
    assert response.status_code == 422
    assert "due_date" in _error_fields(response)
    listing = client.get("/tasks")
    assert listing.status_code == 200
    assert listing.json() == []


def test_list_empty_after_restart(client: TestClient) -> None:  # AC-001.7
    _reset_store()
    assert client.post("/tasks", json={"title": "Buy milk"}).status_code == 201
    assert len(client.get("/tasks").json()) == 1
    _reset_store()  # restart
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []
