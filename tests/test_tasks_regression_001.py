"""Regression guards for spec 001 (create tasks); they pass independently of spec 002."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def _assert_uuid(value: object) -> None:
    assert isinstance(value, str)
    assert str(uuid.UUID(value)) == value


def test_create_task_with_due_date(client: TestClient) -> None:  # AC-001.1
    response = client.post("/tasks", json={"title": "Buy milk", "due_date": "2026-12-24"})
    assert response.status_code == 201
    body = response.json()
    _assert_uuid(body["id"])
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2026-12-24"


def test_create_task_without_due_date(client: TestClient) -> None:  # AC-001.2
    response = client.post("/tasks", json={"title": "Call Anna"})
    assert response.status_code == 201
    body = response.json()
    _assert_uuid(body["id"])
    assert body["title"] == "Call Anna"
    assert body["due_date"] is None


def test_title_of_200_chars_accepted(client: TestClient) -> None:  # AC-001.5
    response = client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201
    assert response.json()["title"] == "x" * 200
