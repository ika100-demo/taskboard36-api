"""Smoke tests for spec 001 (AC-001.1, AC-001.3): base URL only, own `smoke-<uuid>` data."""

from __future__ import annotations

import json
import urllib.request
import uuid

import pytest


def _request(base: str, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(  # noqa: S310
        base + path, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=10) as response:  # noqa: S310
        return response.status, json.load(response)


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    status, body = _request(
        smoke_base_url, "POST", "/tasks", {"title": title, "due_date": "2026-12-24"}
    )
    assert status == 201
    assert isinstance(body, dict)
    assert str(uuid.UUID(body["id"])) == body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2026-12-24"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_tasks_in_creation_order(smoke_base_url: str) -> None:  # AC-001.3
    title_a = f"smoke-{uuid.uuid4()}"
    title_b = f"smoke-{uuid.uuid4()}"
    _, a = _request(smoke_base_url, "POST", "/tasks", {"title": title_a})
    _, b = _request(smoke_base_url, "POST", "/tasks", {"title": title_b})
    status, listing = _request(smoke_base_url, "GET", "/tasks")
    assert status == 200
    assert isinstance(listing, list)
    own = [t for t in listing if t["id"] in (a["id"], b["id"])]  # type: ignore[index]
    assert own == [a, b]


@pytest.mark.smoke
def test_smoke_list_tasks_readable(smoke_base_url: str) -> None:  # AC-001.3 (read-only)
    status, listing = _request(smoke_base_url, "GET", "/tasks")
    assert status == 200
    assert isinstance(listing, list)
