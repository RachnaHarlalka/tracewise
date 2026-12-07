"""Learning aid: save each step of a request as a numbered JSON file.

  flow_dumps/2026-12-01_16-40-22_index_markupsafe/01_request.json, 02_parse_url.json, ...
  flow_dumps/2026-12-01_16-41-05_chat_branch9/01_request.json, ...

On by default. Turn off with REPOLENS_FLOW_DUMP=0.
A hand-made version of what Tracewise spans will record in Phase 2.
Like tracing, it must never break the request: every write swallows its own errors.
"""
import json
import os
import time
from datetime import datetime
from pathlib import Path

from repolens.trace_store import TRACES_DIR

ENABLED = os.getenv("REPOLENS_FLOW_DUMP", "1") != "0"
OUT_ROOT = Path(__file__).resolve().parents[2] / "flow_dumps"


class Recorder:
  def __init__(self, label: str):
    self.n = 0
    self.last = time.perf_counter()
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3]
    self.folder = OUT_ROOT / f"{stamp}_{label}"

  def save(self, name: str, data) -> None:
    if not ENABLED:
      return
    try:
      self.n += 1
      now = time.perf_counter()
      payload = {
        "step": self.n,
        "name": name,
        "seconds_since_previous_step": round(now - self.last, 3),
        "output": data,
      }
      self.last = now
      self.folder.mkdir(parents=True, exist_ok=True)
      path = self.folder / f"{self.n:02d}_{name}.json"
      path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception:
      pass  # a learning aid must never fail the real request


def preview_vector(v: list[float]) -> dict:
  """768 numbers are unreadable; keep the size and the first few."""
  return {"dimensions": len(v), "first_8": [round(x, 4) for x in v[:8]]}


def chunk_dict(c, score=None) -> dict:
  d = {"path": c.path, "start_line": c.start_line, "end_line": c.end_line, "content": c.content}
  return {"score": round(float(score), 4), **d} if score is not None else d


def trace_files() -> set[Path]:
  return set(TRACES_DIR.glob("*.json")) if TRACES_DIR.exists() else set()


def newest_trace(before: set[Path]) -> dict:
  """The trace file chat_turn wrote during this request (rounds, tool calls, tokens)."""
  try:
    new = sorted(trace_files() - before)
    return json.loads(new[-1].read_text()) if new else {}
  except Exception:
    return {}
