"""Lazy Postgres connection pool with bounded timeouts.

Nothing connects at import or construction time. Any unreachable or too-slow
database surfaces as ``StorageUnavailable``.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg_pool import ConnectionPool, PoolTimeout


class StorageUnavailable(Exception):  # noqa: N818 - name fixed by the contract
    """The task storage cannot be reached in time."""


def conninfo_from_env() -> str:
    """Return the conninfo from DATABASE_URL (empty lets libpq use PG* vars)."""
    return os.environ.get("DATABASE_URL", "")


_UNAVAILABLE = (psycopg.OperationalError, psycopg.InterfaceError, PoolTimeout)


class Database:
    def __init__(self, conninfo: str | None = None) -> None:
        self._conninfo = conninfo
        self._pool: ConnectionPool[psycopg.Connection[tuple[Any, ...]]] | None = None
        self._lock = threading.Lock()

    def _get_pool(self) -> ConnectionPool[psycopg.Connection[tuple[Any, ...]]]:
        with self._lock:
            if self._pool is None:
                conninfo = self._conninfo if self._conninfo is not None else conninfo_from_env()
                pool: ConnectionPool[psycopg.Connection[tuple[Any, ...]]] = ConnectionPool(
                    conninfo,
                    min_size=0,
                    max_size=5,
                    timeout=2.5,
                    open=False,
                    check=ConnectionPool.check_connection,
                    reconnect_timeout=10.0,
                    kwargs={"connect_timeout": 3, "options": "-c statement_timeout=2000"},
                )
                pool.open(wait=False)
                self._pool = pool
            return self._pool

    @contextmanager
    def connection(self, timeout: float = 2.5) -> Iterator[psycopg.Connection[tuple[Any, ...]]]:
        try:
            pool = self._get_pool()
            with pool.connection(timeout=timeout) as conn:
                yield conn
        except _UNAVAILABLE as exc:
            raise StorageUnavailable("Task storage is unavailable") from exc

    def close(self) -> None:
        with self._lock:
            pool, self._pool = self._pool, None
        if pool is not None:
            pool.close()
