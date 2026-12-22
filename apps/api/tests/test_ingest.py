"""Tests for POST /ingest.

Unit tests: no Postgres or Redis needed.
- The API key check (get_project_id) is replaced by a fake that returns project 1.
- push_batch is replaced by a fake that records what would have been queued.

Run from apps/api:  uv run pytest -v
"""

import uuid

import pytest
import redis
from fastapi.testclient import TestClient

from tracewise_api.auth import get_project_id
from tracewise_api.main import app
from tracewise_api.routers import ingest as ingest_router

AUTH = {"Authorization": "Bearer test-key"}


# ---------- helpers: build a valid trace / span, override fields per test ----------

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


# ---------- fixtures ----------

@pytest.fixture
def pushed(monkeypatch):
    """Replace push_batch with a fake; returns the list of messages 'queued'."""
    messages = []
    # Patch the name the router uses (it did `from ... import push_batch`).
    monkeypatch.setattr(ingest_router, "push_batch", messages.append)
    return messages


@pytest.fixture
def client():
    """Client with the API key check faked: every request belongs to project 1."""
    app.dependency_overrides[get_project_id] = lambda: 1
    yield TestClient(app)
    app.dependency_overrides.clear()


# ---------- happy path ----------

def test_valid_batch_returns_202_and_queues_one_message(client, pushed):
    trace = make_trace()
    spans = [make_span(trace["id"]), make_span(trace["id"], name="retrieval")]

    res = client.post("/ingest", json={"traces": [trace], "spans": spans}, headers=AUTH)

    assert res.status_code == 202
    assert res.json() == {
        "accepted_traces": 1,
        "accepted_spans": 2,
        "rejected_trace_ids": [],
        "rejected_span_ids": [],
    }
    assert len(pushed) == 1


def test_message_carries_project_id_and_received_at(client, pushed):
    trace = make_trace()
    client.post("/ingest", json={"traces": [trace], "spans": []}, headers=AUTH)

    msg = pushed[0]
    assert msg["project_id"] == 1
    assert msg["received_at"]  # set by the server
    assert msg["traces"][0]["id"] == trace["id"]


def test_message_is_json_safe(client, pushed):
    """UUIDs and datetimes must be strings, or json.dumps in push_batch fails."""
    import json

    trace = make_trace()
    client.post("/ingest", json={"traces": [trace], "spans": [make_span(trace["id"])]}, headers=AUTH)

    json.dumps(pushed[0])  # raises TypeError if a UUID/datetime object slipped through
    assert isinstance(pushed[0]["spans"][0]["id"], str)


def test_only_spans_is_allowed(client, pushed):
    res = client.post("/ingest", json={"spans": [make_span(str(uuid.uuid4()))]}, headers=AUTH)

    assert res.status_code == 202
    assert res.json()["accepted_spans"] == 1


# ---------- partial batches: accept the good, report the bad ----------

def test_one_bad_span_is_rejected_the_rest_are_queued(client, pushed):
    trace = make_trace()
    good = [make_span(trace["id"]) for _ in range(3)]
    bad = make_span(trace["id"], prompt_tokens=-5)

    res = client.post("/ingest", json={"traces": [trace], "spans": good + [bad]}, headers=AUTH)

    assert res.status_code == 202
    body = res.json()
    assert body["accepted_spans"] == 3
    assert body["rejected_span_ids"] == [bad["id"]]
    assert len(pushed[0]["spans"]) == 3


def test_bad_trace_is_rejected(client, pushed):
    bad = make_trace(status="maybe")  # not "success" / "fail"

    res = client.post("/ingest", json={"traces": [bad], "spans": []}, headers=AUTH)

    assert res.status_code == 202
    assert res.json()["rejected_trace_ids"] == [bad["id"]]


def test_item_without_id_is_rejected_without_crashing(client, pushed):
    span = make_span(str(uuid.uuid4()))
    del span["id"]

    res = client.post("/ingest", json={"spans": [span]}, headers=AUTH)

    assert res.status_code == 202
    assert res.json()["rejected_span_ids"] == [None]


def test_all_invalid_queues_nothing(client, pushed):
    bad = make_span(str(uuid.uuid4()), status="maybe")

    res = client.post("/ingest", json={"spans": [bad]}, headers=AUTH)

    assert res.status_code == 202
    assert res.json()["rejected_span_ids"] == [bad["id"]]
    assert pushed == []


# ---------- broken requests ----------

def test_wrong_body_shape_is_422(client, pushed):
    res = client.post("/ingest", json={"traces": "hello"}, headers=AUTH)

    assert res.status_code == 422
    assert pushed == []


def test_missing_api_key_is_rejected(pushed):
    """No override here: the real HTTPBearer check runs (no DB needed for a missing header)."""
    res = TestClient(app).post("/ingest", json={"traces": [], "spans": []})

    assert res.status_code in (401, 403)  # FastAPI versions differ on which one
    assert pushed == []


# ---------- queue down ----------

def test_redis_down_returns_503(client, monkeypatch):
    def broken_push(msg):
        raise redis.exceptions.ConnectionError("redis is down")

    monkeypatch.setattr(ingest_router, "push_batch", broken_push)
    trace = make_trace()

    res = client.post("/ingest", json={"traces": [trace], "spans": []}, headers=AUTH)

    assert res.status_code == 503
