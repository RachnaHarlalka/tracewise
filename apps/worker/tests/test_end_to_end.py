"""The whole pipeline against real services: SDK-style HTTP call → API → Redis → worker → Postgres.

Needs `docker compose up -d`. Uses its own queue names, so a worker running in another
terminal is not affected, and deletes its test project at the end (rows go with it).
"""

import hashlib
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

import tracewise_api.services.queue as api_queue
import worker.main as wm
from conftest import make_span, make_trace
from tracewise_api.auth import DB_URL
from tracewise_api.main import app

TEST_QUEUE = "tracewise:test:ingest"
TEST_DEAD = "tracewise:test:ingest:dead"


class QueueEmpty(Exception):
    pass


@pytest.fixture
def stack(redis_up, monkeypatch):
    """A real project + API key in Postgres, and both API and worker pointed at test queues."""
    try:
        admin = psycopg.connect(DB_URL, autocommit=True, connect_timeout=2)
    except psycopg.OperationalError:
        pytest.skip("Tracewise Postgres not running (docker compose up -d)")

    key = f"test-key-{uuid.uuid4()}"
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    project_id = admin.execute(
        "INSERT INTO projects (name, api_key_hash) VALUES ('e2e-test', %s) RETURNING id", (key_hash,)
    ).fetchone()[0]

    monkeypatch.setattr(api_queue, "INGEST_QUEUE", TEST_QUEUE)  # where the API pushes
    monkeypatch.setattr(wm, "INGEST_QUEUE", TEST_QUEUE)         # where the worker pops
    monkeypatch.setattr(wm, "DEAD_QUEUE", TEST_DEAD)
    redis_up.delete(TEST_QUEUE, TEST_DEAD)

    yield {"client": TestClient(app), "key": key, "project_id": project_id, "db": admin, "redis": redis_up}

    admin.execute("DELETE FROM projects WHERE id = %s", (project_id,))  # cascades to traces/spans
    admin.close()
    redis_up.delete(TEST_QUEUE, TEST_DEAD)


def run_worker_until_empty(redis_client, monkeypatch):
    """Run the real worker loop; stop it when the test queue is empty."""

    class StopWhenEmpty:
        def brpop(self, key, timeout=0):
            item = redis_client.brpop(key, timeout=1)
            if item is None:
                raise QueueEmpty
            return item

        def __getattr__(self, name):  # lpush / rpush go to real Redis
            return getattr(redis_client, name)

    monkeypatch.setattr(wm, "r", StopWhenEmpty())
    with pytest.raises(QueueEmpty):
        wm.main()


def counts(stack):
    db, pid = stack["db"], stack["project_id"]
    return (
        db.execute("SELECT count(*) FROM traces WHERE project_id = %s", (pid,)).fetchone()[0],
        db.execute("SELECT count(*) FROM spans WHERE project_id = %s", (pid,)).fetchone()[0],
    )


def post(stack, body, key=None):
    return stack["client"].post(
        "/ingest", json=body, headers={"Authorization": f"Bearer {key or stack['key']}"}
    )


def test_batch_goes_all_the_way_to_postgres(stack, monkeypatch):
    trace = make_trace()
    res = post(stack, {"traces": [trace], "spans": [make_span(trace["id"]), make_span(trace["id"])]})

    assert res.status_code == 202
    assert stack["redis"].llen(TEST_QUEUE) == 1  # waiting in the queue, not in Postgres yet
    assert counts(stack) == (0, 0)

    run_worker_until_empty(stack["redis"], monkeypatch)

    assert counts(stack) == (1, 2)
    assert stack["redis"].llen(TEST_QUEUE) == 0


def test_sdk_retry_of_same_batch_is_stored_once(stack, monkeypatch):
    trace = make_trace()
    body = {"traces": [trace], "spans": [make_span(trace["id"])]}

    post(stack, body)
    post(stack, body)  # the 202 was "lost", so the SDK sends it again
    run_worker_until_empty(stack["redis"], monkeypatch)

    assert counts(stack) == (1, 1)


def test_bad_span_is_rejected_by_api_and_the_rest_is_stored(stack, monkeypatch):
    trace = make_trace()
    bad = make_span(trace["id"], prompt_tokens=-5)
    res = post(stack, {"traces": [trace], "spans": [make_span(trace["id"]), bad]})

    assert res.json()["rejected_span_ids"] == [bad["id"]]
    run_worker_until_empty(stack["redis"], monkeypatch)
    assert counts(stack) == (1, 1)


def test_wrong_api_key_is_401_and_nothing_is_queued(stack):
    res = post(stack, {"traces": [make_trace()], "spans": []}, key="not-a-real-key")

    assert res.status_code == 401
    assert stack["redis"].llen(TEST_QUEUE) == 0


def test_message_for_deleted_project_ends_in_dead_letter(stack, monkeypatch):
    post(stack, {"traces": [make_trace()], "spans": []})       # accepted while the project exists
    stack["db"].execute("DELETE FROM projects WHERE id = %s", (stack["project_id"],))

    run_worker_until_empty(stack["redis"], monkeypatch)

    assert stack["redis"].llen(TEST_DEAD) == 1


def test_token_count_too_big_for_database_is_dead_lettered_not_a_crash(stack, monkeypatch):
    trace = make_trace()
    post(stack, {"traces": [trace], "spans": [make_span(trace["id"], prompt_tokens=3_000_000_000)]})

    run_worker_until_empty(stack["redis"], monkeypatch)   # would raise DataError if not handled

    assert stack["redis"].llen(TEST_DEAD) == 1
    assert counts(stack) == (0, 0)                        # all or nothing: the trace isn't saved either
