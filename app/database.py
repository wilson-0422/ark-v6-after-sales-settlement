"""SQLite helpers with a per-request SQL counter.

Every query executed through :func:`execute_counted` increments a
thread-local counter, so each HTTP response can report ``X-Query-Count``
and ``X-Elapsed-Ms`` headers. The counter is what the benchmark scripts
and the problem log use to measure how chatty an endpoint is.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager

from .config import DB_PATH

_local = threading.local()


def _counter() -> dict:
    counter = getattr(_local, "counter", None)
    if counter is None:
        counter = {"count": 0}
        _local.counter = counter
    return counter


def reset_query_count() -> None:
    _counter()["count"] = 0


def get_query_count() -> int:
    return _counter()["count"]


def execute_counted(conn: sqlite3.Connection, sql: str, params=()):
    _counter()["count"] += 1
    return conn.execute(sql, params)


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()
