"""save_data against the real Postgres (integration). Every test is rolled back."""

import uuid

import psycopg
import pytest

from conftest import make_span, make_trace
from worker.main import save_data


def count(db, table, project_id):
    return db.execute(f"SELECT count(*) FROM {table} WHERE project_id = %s", (project_id,)).fetchone()[0]


def message(project_id, traces, spans):
    return {"project_id": project_id, "received_at": "2026-12-22T10:00:03+00:00", "traces": traces, "spans": spans}


def test_saves_traces_and_spans_with_project_id(db, project_id):
    trace = make_trace()
    msg = message(project_id, [trace], [make_span(trace["id"]), make_span(trace["id"], name="retrieval")])

    save_data(db, msg)

    assert count(db, "traces", project_id) == 1
    assert count(db, "spans", project_id) == 2


def test_same_message_twice_is_saved_once(db, project_id):
    trace = make_trace()
    msg = message(project_id, [trace], [make_span(trace["id"])])

    save_data(db, msg)
    save_data(db, msg)  # an SDK retry / duplicate delivery

    assert count(db, "traces", project_id) == 1
    assert count(db, "spans", project_id) == 1


def test_json_columns_keep_dicts_strings_and_null(db, project_id):
    trace = make_trace(input={"q": "hi"}, output=None, metadata={"repo": "x/y"})
    span = make_span(trace["id"], input="plain text", output={"answer": 42})
    save_data(db, message(project_id, [trace], [span]))

    t_input, t_output, t_meta = db.execute(
        "SELECT input, output, metadata FROM traces WHERE id = %s", (trace["id"],)
    ).fetchone()
    s_input, s_output = db.execute("SELECT input, output FROM spans WHERE id = %s", (span["id"],)).fetchone()

    assert t_input == {"q": "hi"}
    assert t_output is None  # SQL NULL, not JSON null
    assert t_meta == {"repo": "x/y"}
    assert s_input == "plain text"
    assert s_output == {"answer": 42}


def test_spans_can_arrive_before_their_trace(db, project_id):
    """No foreign key on trace_id on purpose: children often arrive first."""
    span = make_span(str(uuid.uuid4()))
    save_data(db, message(project_id, [], [span]))

    assert count(db, "spans", project_id) == 1


def test_unknown_project_raises_foreign_key_violation(db):
    msg = message(999_999, [make_trace()], [])

    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        save_data(db, msg)


def test_all_or_nothing_when_one_row_fails(db, project_id):
    """One bad span (fails the status CHECK) must roll back the whole message, trace included."""
    trace = make_trace()
    bad_span = make_span(trace["id"], status="maybe")

    with pytest.raises(psycopg.errors.CheckViolation):
        save_data(db, message(project_id, [trace], [make_span(trace["id"]), bad_span]))

    assert count(db, "traces", project_id) == 0
    assert count(db, "spans", project_id) == 0
