"""Step 7 learning aid: run /index and /chat step by step and save every step's output.

Same steps, same order as api.py, but each step writes a numbered JSON file so the
whole flow can be read top to bottom:

  flow_dumps/<timestamp>/index/01_request.json, 02_parse_url.json, ...
  flow_dumps/<timestamp>/chat/01_request.json,  02_get_branch.json, ...

This is a hand-made version of what Tracewise spans will record automatically in Phase 2.

Usage (from apps/repolens, Postgres + Ollama running):
  uv run python experiments/step07_flow_dump.py https://github.com/pallets/markupsafe "What does escape() do?"
  add --reindex to force the full indexing path on a repo that is already 'ready'
"""
import argparse
import json
import time
import uuid
from datetime import datetime
from pathlib import Path

from repolens.chat import build_prompt, chat_turn
from repolens.config import EMBEDDING_MODEL_NAME, SYSTEM_PROMPT_TEXT, TopK
from repolens.db import (
  claim_for_indexing, connect, get_branch, get_or_create_branch, get_or_create_repo,
  load_files, save_index, search_chunks,
)
from repolens.embeddings import embed_data
from repolens.ingest import get_default_branch, ingest, parse_repo_url, to_zip_url
from repolens.trace_store import TRACES_DIR

OUT_ROOT = Path(__file__).resolve().parents[1] / "flow_dumps"


class Recorder:
  """Writes 01_name.json, 02_name.json, ... into one folder, timing each step."""

  def __init__(self, folder: Path):
    self.folder = folder
    self.folder.mkdir(parents=True, exist_ok=True)
    self.n = 0
    self.last = time.perf_counter()

  def save(self, name: str, data) -> None:
    self.n += 1
    now = time.perf_counter()
    payload = {"step": self.n, "name": name, "seconds_since_previous_step": round(now - self.last, 3), "output": data}
    self.last = now
    path = self.folder / f"{self.n:02d}_{name}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"  {path.relative_to(OUT_ROOT.parent)}")


def preview_vector(v: list[float]) -> dict:
  # 768 numbers are unreadable; show the size and the first few.
  return {"dimensions": len(v), "first_8": [round(x, 4) for x in v[:8]]}


def chunk_dict(c, score=None) -> dict:
  d = {"path": c.path, "start_line": c.start_line, "end_line": c.end_line, "content": c.content}
  if score is not None:
    d = {"score": round(float(score), 4), **d}
  return d


# ---------------------------------------------------------------- /index

def run_index(rec: Recorder, repo_url: str, branch_arg: str | None, reindex: bool) -> int | None:
  rec.save("request", {"repo_url": repo_url, "branch": branch_arg})

  owner, repo, url_branch = parse_repo_url(repo_url)
  rec.save("parse_url", {"owner": owner, "repo": repo, "branch_in_url": url_branch})

  default = None if (branch_arg or url_branch) else get_default_branch(owner, repo)
  branch = branch_arg or url_branch or default
  rec.save("resolve_branch", {
    "from_request": branch_arg, "from_url": url_branch, "from_github_default": default, "chosen": branch,
  })
  if branch is None:
    rec.save("stop", {"http": 404, "why": "repo not found on GitHub"})
    return None

  with connect() as conn:
    repo_id = get_or_create_repo(conn, owner, repo, f"https://github.com/{owner}/{repo}")
    rec.save("get_or_create_repo", {"repo_id": repo_id})

    branch_id = get_or_create_branch(conn, repo_id, branch)
    rec.save("get_or_create_branch", {"branch_id": branch_id, "status_now": get_branch(conn, branch_id)[2]})

    if reindex:  # learning aid only: pretend it was never indexed
      conn.execute("UPDATE branches SET status = 'queued' WHERE id = %s", (branch_id,))

    claimed = claim_for_indexing(conn, branch_id)
    status = get_branch(conn, branch_id)[2]
    rec.save("claim_for_indexing", {"claimed": claimed, "status_now": status})

  if not claimed:
    outcome = {"http": 200, "reused": True} if status == "ready" else {"http": 409, "why": "already indexing"}
    rec.save("response", {"branch_id": branch_id, "status": status, **outcome})
    return branch_id if status == "ready" else None

  zip_url = to_zip_url(repo_url, branch)
  rec.save("zip_url", {"zip_url": zip_url})

  chunks, files = ingest(zip_url)
  rec.save("ingest_files", {
    "file_count": len(files),
    "files": {path: f"{len(text)} chars, {len(text.splitlines())} lines" for path, text in files.items()},
  })
  rec.save("chunks", {"chunk_count": len(chunks), "chunks": [chunk_dict(c) for c in chunks]})

  texts = ["search_document: " + c.content for c in chunks]
  rec.save("embedding_input", {"count": len(texts), "first_text": texts[0] if texts else None})

  embeddings = embed_data(texts)
  for c, e in zip(chunks, embeddings):
    c.embedding = e
  rec.save("embeddings", {
    "count": len(embeddings),
    "first_chunk": {"path": chunks[0].path, **preview_vector(embeddings[0])} if chunks else None,
  })

  with connect() as conn:
    save_index(conn, branch_id, files, chunks, EMBEDDING_MODEL_NAME)
    counts = conn.execute(
      """SELECT (SELECT count(*) FROM files WHERE branch_id = %(b)s),
                (SELECT count(*) FROM chunks WHERE branch_id = %(b)s),
                (SELECT status FROM branches WHERE id = %(b)s)""",
      {"b": branch_id},
    ).fetchone()
  rec.save("save_index", {"rows_in_files": counts[0], "rows_in_chunks": counts[1], "status_now": counts[2]})

  rec.save("response", {
    "branch_id": branch_id, "owner": owner, "repo": repo, "branch": branch,
    "status": "ready", "total_chunks": len(chunks), "reused": False,
  })
  return branch_id


# ---------------------------------------------------------------- /chat

def run_chat(rec: Recorder, branch_id: int, question: str) -> None:
  rec.save("request", {"branch_id": branch_id, "question": question, "session_id": None})

  with connect() as conn:
    branch = get_branch(conn, branch_id)
    rec.save("get_branch", {"row": branch, "meaning": "(repo name, owner, status)"})
    if branch is None or branch[2] != "ready":
      rec.save("stop", {"http": 404 if branch is None else 409})
      return
    name, owner, _ = branch

    q_text = "search_query: " + question
    q_vec = embed_data([q_text])[0]
    rec.save("embed_question", {"text_sent": q_text, **preview_vector(q_vec)})

    results = search_chunks(conn, branch_id, q_vec, TopK)
    rec.save("search_chunks", {"k": TopK, "results_best_first": [chunk_dict(c, s) for s, c in results]})

    files = load_files(conn, branch_id)
    rec.save("load_files", {"file_count": len(files), "paths": list(files)})

  session_id = str(uuid.uuid4())
  history = [{"role": "system", "content": SYSTEM_PROMPT_TEXT}]
  rec.save("session", {"new_session": True, "session_id": session_id, "history_before": list(history)})

  rec.save("augmented_prompt", {"prompt": build_prompt(question, results)})

  before = set(TRACES_DIR.glob("*.json")) if TRACES_DIR.exists() else set()
  response = chat_turn(question, history, results, owner, name, files)
  new_traces = sorted(set(TRACES_DIR.glob("*.json")) - before)
  trace = json.loads(new_traces[-1].read_text()) if new_traces else {}
  rec.save("llm_tool_loop", {
    "rounds": trace.get("rounds"),
    "hit_round_limit": trace.get("hit_round_limit"),
    "total_prompt_tokens": trace.get("total_prompt_tokens"),
    "total_output_tokens": trace.get("total_output_tokens"),
  })

  rec.save("history_after", {"history": history})

  rec.save("response", {
    "answer": response.message.content,
    "session_id": session_id,
    "prompt_tokens": response.prompt_eval_count,
    "output_tokens": response.eval_count,
  })


def main() -> None:
  p = argparse.ArgumentParser()
  p.add_argument("repo_url")
  p.add_argument("question")
  p.add_argument("--branch")
  p.add_argument("--reindex", action="store_true")
  args = p.parse_args()

  run_dir = OUT_ROOT / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
  print("index:")
  branch_id = run_index(Recorder(run_dir / "index"), args.repo_url, args.branch, args.reindex)
  if branch_id is None:
    print("indexing did not give a ready branch; skipping chat")
    return
  print("chat:")
  run_chat(Recorder(run_dir / "chat"), branch_id, args.question)
  print(f"\nRead it top to bottom: {run_dir}")


if __name__ == "__main__":
  main()
