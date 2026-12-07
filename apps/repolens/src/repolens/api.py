import os
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from repolens.chat import build_prompt, chat_turn
from repolens.config import EMBEDDING_MODEL_NAME, SYSTEM_PROMPT_TEXT, TopK
from repolens.db import (
  connect, get_branch, get_or_create_branch, get_or_create_repo, load_files,
  claim_for_indexing, mark_failed, save_index, search_chunks,
)
from repolens.embeddings import embed_data
from repolens.flow_dump import Recorder, chunk_dict, newest_trace, preview_vector, trace_files
from repolens.ingest import get_default_branch, ingest, parse_repo_url, to_zip_url
from repolens.schemas import ChatRequest, ChatResponse, IndexRequest, IndexResponse


app = FastAPI()

# The web UI (apps/repolens-web) runs on another origin and calls this API from the browser.
app.add_middleware(
  CORSMiddleware,
  allow_origins=os.getenv("REPOLENS_CORS_ORIGINS", "http://localhost:3000").split(","),
  allow_methods=["GET", "POST"],
  allow_headers=["Content-Type"],
)

# session_id -> chat history. In memory: lost on restart (fine for now).
sessions: dict[str, list] = {}

# rec.save(...) lines write each step to flow_dumps/ (learning aid, see flow_dump.py).


@app.get("/")
async def root():
  return {"message":"Hello world"}

@app.get("/health")
def health():
  return {"status":"ok"}


@app.post("/index", response_model=IndexResponse)
def index(req: IndexRequest):
  rec = Recorder("index")
  rec.save("request", req.model_dump())

  # 1. Which repo? A bad URL is the client's mistake -> 400.
  try:
    owner, repo, url_branch = parse_repo_url(req.repo_url)
  except ValueError as err:
    rec.save("stop_400", {"error": str(err)})
    raise HTTPException(400, str(err))
  rec.save("parse_url", {"owner": owner, "repo": repo, "branch_in_url": url_branch})

  # 2. Which branch? Explicit > in the URL > the repo's default on GitHub.
  branch = req.branch or url_branch or get_default_branch(owner, repo)
  rec.save("resolve_branch", {"from_request": req.branch, "from_url": url_branch, "chosen": branch})
  if branch is None:
    rec.save("stop_404", {"error": "repo not found on GitHub"})
    raise HTTPException(404, "Repo not found on GitHub (or GitHub unreachable)")

  # 3. Make sure the repo and branch rows exist, then try to claim the indexing job.
  #    Only one request can win the claim; the others see why they lost.
  with connect() as conn:
    repo_id = get_or_create_repo(conn, owner, repo, f"https://github.com/{owner}/{repo}")
    rec.save("get_or_create_repo", {"repo_id": repo_id})
    branch_id = get_or_create_branch(conn, repo_id, branch)
    rec.save("get_or_create_branch", {"branch_id": branch_id})
    claimed = claim_for_indexing(conn, branch_id)
    if not claimed:
      _, _, status = get_branch(conn, branch_id)
    rec.save("claim_for_indexing", {"claimed": claimed, "status_if_lost": None if claimed else status})
  if not claimed:
    if status == "ready":
      rec.save("response_reused", {"branch_id": branch_id, "reused": True})
      return IndexResponse(
        branch_id=branch_id, owner=owner, repo=repo, branch=branch,
        status=status, total_chunks=None, reused=True,
      )
    rec.save("stop_409", {"error": "already being indexed"})
    raise HTTPException(409, "This branch is already being indexed. Try again shortly.")

  try:
    # 4. Download + chunk + embed. Slow, so no DB connection is held here.
    zip_url = to_zip_url(req.repo_url, branch)
    chunks, files = ingest(zip_url)
    rec.save("ingest_files", {
      "zip_url": zip_url,
      "file_count": len(files),
      "files": {p: f"{len(t)} chars, {len(t.splitlines())} lines" for p, t in files.items()},
    })
    rec.save("chunks", {"chunk_count": len(chunks), "chunks": [chunk_dict(c) for c in chunks]})
    if not chunks:
      raise HTTPException(404, f"Nothing downloaded for branch '{branch}'. Is the repo public?")
    embeddings = embed_data(["search_document: " + c.content for c in chunks])
    for chunk, embedding in zip(chunks, embeddings):
      chunk.embedding = embedding
    rec.save("embeddings", {
      "count": len(embeddings),
      "prefix": "search_document: ",
      "first_chunk": {"path": chunks[0].path, **preview_vector(embeddings[0])},
    })

    # 5. Save everything in one transaction (save_index marks the branch 'ready').
    with connect() as conn:
      save_index(conn, branch_id, files, chunks, EMBEDDING_MODEL_NAME)
    rec.save("save_index", {"files_saved": len(files), "chunks_saved": len(chunks), "status": "ready"})
  except Exception as err:
    # Record the failure, then let the error reach the client as before.
    reason = err.detail if isinstance(err, HTTPException) else repr(err)
    with connect() as conn:
      mark_failed(conn, branch_id, reason)
    rec.save("mark_failed", {"error": reason})
    raise

  result = IndexResponse(
    branch_id=branch_id, owner=owner, repo=repo, branch=branch,
    status="ready", total_chunks=len(chunks), reused=False,
  )
  rec.save("response", result.model_dump())
  return result


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
  rec = Recorder(f"chat_branch{req.branch_id}")
  rec.save("request", req.model_dump())

  # 1. Load what we need from Postgres, then close the connection.
  with connect() as conn:
    branch = get_branch(conn, req.branch_id)
    rec.save("get_branch", {"row": branch, "meaning": "(repo name, owner, status)"})
    if branch is None:
      rec.save("stop_404", {"error": "branch does not exist"})
      raise HTTPException(404, "Branch does not exist")
    name, owner, status = branch
    if status != "ready":
      rec.save("stop_409", {"error": f"status is {status}"})
      raise HTTPException(409, f"Branch is not indexed yet (status: {status})")

    question_embedding = embed_data(["search_query: " + req.question])[0]
    rec.save("embed_question", {"text_sent": "search_query: " + req.question, **preview_vector(question_embedding)})
    results = search_chunks(conn, req.branch_id, question_embedding, TopK)
    rec.save("search_chunks", {"k": TopK, "results_best_first": [chunk_dict(c, s) for s, c in results]})
    files = load_files(conn, req.branch_id)
    rec.save("load_files", {"file_count": len(files), "paths": list(files)})

  # 2. Find this conversation's history, or start a new one.
  if req.session_id in sessions:
    session_id = req.session_id
  else:
    session_id = str(uuid.uuid4())
    sessions[session_id] = [{"role": "system", "content": SYSTEM_PROMPT_TEXT}]
  history = sessions[session_id]
  rec.save("session", {
    "reused_session": req.session_id == session_id,
    "session_id": session_id,
    "history_before": list(history),
  })
  rec.save("augmented_prompt", {"prompt": build_prompt(req.question, results)})

  # 3. Ask the model. chat_turn appends the question and answer to history itself.
  before = trace_files()
  response = chat_turn(req.question, history, results, owner, name, files)
  trace = newest_trace(before)
  rec.save("llm_tool_loop", {
    "rounds": trace.get("rounds"),
    "hit_round_limit": trace.get("hit_round_limit"),
    "total_prompt_tokens": trace.get("total_prompt_tokens"),
    "total_output_tokens": trace.get("total_output_tokens"),
  })
  rec.save("history_after", {"history": history})

  # 4. Send back the answer and the session_id for the next question.
  result = ChatResponse(
    answer=response.message.content,
    session_id=session_id,
    prompt_tokens=response.prompt_eval_count,
    output_tokens=response.eval_count,
  )
  rec.save("response", result.model_dump())
  return result
