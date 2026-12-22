"""The worker loop (unit tests): Redis, Postgres and sleep are all faked, so these run anywhere.

main() loops forever, so the fake Redis raises QueueEmpty when there is nothing left:
that's how each test ends the loop.
"""

import json

import psycopg
import pytest

import worker.main as wm


class QueueEmpty(Exception):
    pass


class FakeRedis:
    """Just enough of Redis: lists with lpush / rpush / brpop."""

    def __init__(self, *messages):
        self.lists = {wm.INGEST_QUEUE: []}
        for m in messages:
            self.lpush(wm.INGEST_QUEUE, m)

    def lpush(self, key, value):
        self.lists.setdefault(key, []).insert(0, value)

    def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)

    def brpop(self, key, timeout=0):
        items = self.lists.get(key, [])
        if not items:
            raise QueueEmpty
        return key, items.pop()


@pytest.fixture
def fake(monkeypatch):
    """Patch Redis, connect, save_data and sleep. Returns a dict to set up and inspect."""
    state = {
        "redis": FakeRedis(),
        "connects": [],          # one entry per psycopg.connect call
        "connect_results": [],   # what each connect returns/raises (default: a new fake conn)
        "saves": [],             # (conn, msg) for every save_data call
        "save_results": [],      # what each save_data raises (default: success)
        "sleeps": [],
    }

    def fake_connect(*args, **kwargs):
        n = len(state["connects"])
        state["connects"].append(n)
        if state["connect_results"]:
            result = state["connect_results"].pop(0)
            if isinstance(result, Exception):
                raise result
        return f"conn-{n}"

    def fake_save(conn, msg):
        state["saves"].append((conn, msg))
        if state["save_results"]:
            result = state["save_results"].pop(0)
            if isinstance(result, Exception):
                raise result

    monkeypatch.setattr(wm.psycopg, "connect", fake_connect)
    monkeypatch.setattr(wm, "save_data", fake_save)
    monkeypatch.setattr(wm.time, "sleep", state["sleeps"].append)
    monkeypatch.setattr(wm, "r", state["redis"])
    return state


def run(state, *messages):
    for m in messages:
        state["redis"].lpush(wm.INGEST_QUEUE, m)
    with pytest.raises(QueueEmpty):
        wm.main()


def msg(project_id=1):
    return json.dumps({"project_id": project_id, "received_at": "x", "traces": [{"id": "t1"}], "spans": []})


def dead(state):
    return state["redis"].lists.get(wm.DEAD_QUEUE, [])


# ---------- happy path ----------

def test_valid_message_is_saved_with_the_open_connection(fake):
    run(fake, msg())

    assert len(fake["saves"]) == 1
    conn, saved = fake["saves"][0]
    assert conn == "conn-0"
    assert saved["project_id"] == 1
    assert dead(fake) == []


def test_messages_are_processed_oldest_first(fake):
    run(fake, msg(1), msg(2), msg(3))

    assert [m["project_id"] for _, m in fake["saves"]] == [1, 2, 3]


def test_connects_once_for_many_messages(fake):
    run(fake, msg(), msg(), msg())

    assert len(fake["connects"]) == 1


# ---------- permanent failures: dead-letter list, keep going ----------

def test_broken_json_goes_to_dead_letter_and_loop_continues(fake):
    run(fake, "not json", msg(2))

    assert dead(fake) == ["not json"]
    assert [m["project_id"] for _, m in fake["saves"]] == [2]  # the next message still got saved


def test_unknown_project_goes_to_dead_letter_and_loop_continues(fake):
    fake["save_results"] = [psycopg.errors.ForeignKeyViolation("no such project")]
    bad = msg(999)

    run(fake, bad, msg(2))

    assert dead(fake) == [bad]
    assert len(fake["saves"]) == 2


# ---------- temporary failure: Postgres down ----------

def test_postgres_down_puts_message_back_waits_reconnects_and_retries(fake):
    fake["save_results"] = [psycopg.OperationalError("server closed the connection")]
    m = msg()

    run(fake, m)

    assert fake["sleeps"] == [5]
    assert len(fake["connects"]) == 2               # start + one reconnect
    assert [c for c, _ in fake["saves"]] == ["conn-0", "conn-1"]  # retried on the NEW connection
    assert dead(fake) == []                         # not lost, not dead-lettered


def test_message_is_retried_before_newer_messages(fake):
    """The put-back message must be the next one popped, not sent to the back of the line."""
    fake["save_results"] = [psycopg.OperationalError("down")]

    run(fake, msg(1), msg(2))

    assert [m["project_id"] for _, m in fake["saves"]] == [1, 1, 2]


def test_reconnect_failing_does_not_crash_and_retries_again(fake):
    down = psycopg.OperationalError("down")
    fake["save_results"] = [down, down]                     # two failed saves
    fake["connect_results"] = [None, down]                  # start ok, first reconnect fails, second ok

    run(fake, msg())

    assert fake["sleeps"] == [5, 5]
    assert len(fake["saves"]) == 3                          # fail, fail, then saved
    assert dead(fake) == []


def test_data_the_database_rejects_goes_to_dead_letter(fake):
    """e.g. a token count too big for INTEGER: parked, not a crash."""
    fake["save_results"] = [psycopg.DataError("integer out of range")]
    bad = msg(1)

    run(fake, bad, msg(2))

    assert dead(fake) == [bad]
    assert len(fake["saves"]) == 2


def test_message_missing_fields_goes_to_dead_letter(fake, monkeypatch):
    monkeypatch.setattr(wm, "save_data", lambda conn, m: m["traces"])  # real code reads msg["traces"]
    bad = json.dumps({"project_id": 1})

    run(fake, bad)

    assert dead(fake) == [bad]
