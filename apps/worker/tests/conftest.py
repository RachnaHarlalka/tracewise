"""Shared test helpers for the worker.

Two kinds of tests live here:
- unit tests (test_main_loop.py): no Postgres or Redis needed, everything is faked.
- integration tests (test_save_data.py, test_end_to_end.py): need `docker compose up -d`.
  They are skipped automatically if Postgres or Redis is not reachable.
"""

import uuid

import psycopg
import pytest
import redis

from tracewise_api.auth import DB_URL
from tracewise_api.services.queue import r as real_redis


def make_trace(**overrides):
    trace = {
        "id": str(uuid.uuid4()),
        "name": "chat",
        "status": "success",
        "start_time": "2026-12-22T10:00:00Z",
        "end_time": "2026-12-22T10:00:02Z",
        "input": {"question": "which file defines the router?"},
    }
    trace.update(overrides)
    return trace


def make_span(trace_id, **overrides):
    span = {
        "id": str(uuid.uuid4()),
        "trace_id": trace_id,
        "name": "llm_call",
        "status": "success",
        "model": "llama3.2:3b",
        "prompt_tokens": 812,
        "output_tokens": 95,
        "start_time": "2026-12-22T10:00:01Z",
        "end_time": "2026-12-22T10:00:02Z",
    }
    span.update(overrides)
    return span


@pytest.fixture
def db():
    """A Postgres connection whose changes are always rolled back: tests leave no rows behind."""
    try:
        conn = psycopg.connect(DB_URL, connect_timeout=2)
    except psycopg.OperationalError:
        pytest.skip("Tracewise Postgres not running (docker compose up -d)")
    conn.execute("SELECT 1")  # opens the outer transaction; save_data's transaction becomes a savepoint
    yield conn
    conn.rollback()
    conn.close()


@pytest.fixture
def project_id(db):
    """A throwaway project inside the rolled-back transaction."""
    return db.execute(
        "INSERT INTO projects (name, api_key_hash) VALUES ('test', %s) RETURNING id",
        (f"test-{uuid.uuid4()}",),
    ).fetchone()[0]


@pytest.fixture
def redis_up():
    try:
        real_redis.ping()
    except redis.exceptions.ConnectionError:
        pytest.skip("Redis not running (docker compose up -d)")
    return real_redis
