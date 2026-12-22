import json
import time

import psycopg
from psycopg.types.json import Jsonb
from tracewise_api.auth import DB_URL
from tracewise_api.services.queue import INGEST_QUEUE, r

DEAD_QUEUE = "tracewise:ingest:dead"


TRACE_SQL = """
  INSERT INTO traces (id, project_id, name, status, failed_reason, start_time, end_time,
                      input, output, session_id, metadata)
  VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
  ON CONFLICT (id) DO NOTHING
"""

SPAN_SQL = """
  INSERT INTO spans (id, project_id, trace_id, parent_span_id, name, model, status, failed_reason,
                     prompt_tokens, output_tokens, start_time, end_time, input, output, metadata)
  VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
  ON CONFLICT (id) DO NOTHING
"""


def json_or_none(value):
  # JSONB columns need the value wrapped; keep None as SQL NULL.
  return None if value is None else Jsonb(value)


def save_data(conn, msg):
  """Save one queued message (its traces and spans) in one transaction: all or nothing."""
  project_id = msg["project_id"]

  # One tuple per row, in the same order as the column list in the SQL.
  trace_rows = [
    (t["id"], project_id, t.get("name"), t["status"], t.get("failed_reason"),
     t["start_time"], t.get("end_time"),
     json_or_none(t.get("input")), json_or_none(t.get("output")),
     t.get("session_id"), json_or_none(t.get("metadata")))
    for t in msg["traces"]
  ]
  span_rows = [
    (s["id"], project_id, s["trace_id"], s.get("parent_span_id"), s["name"], s.get("model"),
     s["status"], s.get("failed_reason"), s.get("prompt_tokens"), s.get("output_tokens"),
     s["start_time"], s.get("end_time"),
     json_or_none(s.get("input")), json_or_none(s.get("output")), json_or_none(s.get("metadata")))
    for s in msg["spans"]
  ]

  with conn.transaction():
    with conn.cursor() as cur:
      if trace_rows:
        cur.executemany(TRACE_SQL, trace_rows)
      if span_rows:
        cur.executemany(SPAN_SQL, span_rows)


def main():
  conn = psycopg.connect(DB_URL)  # plain variable, so it can be replaced after a reconnect
  print("worker started")

  while True:
    item = r.brpop(INGEST_QUEUE, timeout=2)
    if item is None:
      continue
    _, raw = item

    try:
      msg = json.loads(raw)
      save_data(conn, msg)
      print(f"saved {len(msg['traces'])} traces, {len(msg['spans'])} spans")

    except (json.JSONDecodeError, KeyError, psycopg.IntegrityError, psycopg.DataError) as e:
      # Bad message: retrying won't help, so park it.
      r.lpush(DEAD_QUEUE, raw)
      print(f"dead-lettered: {e}")

    except psycopg.OperationalError:
      # Postgres is down: put the message back (it's popped next), wait, try to reconnect.
      r.rpush(INGEST_QUEUE, raw)
      print("postgres down, retrying in 5s")
      time.sleep(5)
      try:
        conn = psycopg.connect(DB_URL)
      except psycopg.OperationalError:
        pass  # still down; the next round fails again and waits again



if __name__ == "__main__":
  main()
