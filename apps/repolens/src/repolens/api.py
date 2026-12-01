import uuid

from fastapi import FastAPI, HTTPException

from repolens.chat import chat_turn
from repolens.config import EMBEDDING_MODEL_NAME, SYSTEM_PROMPT_TEXT, TopK
from repolens.db import (
  connect, get_branch, get_or_create_branch, get_or_create_repo, load_files, save_index, search_chunks,
)
from repolens.embeddings import embed_data
from repolens.ingest import get_default_branch, ingest, parse_repo_url, to_zip_url
from repolens.schemas import ChatRequest, ChatResponse, IndexRequest, IndexResponse


app = FastAPI()

# session_id -> chat history. In memory: lost on restart (fine for now).
sessions: dict[str, list] = {}


@app.get("/")
async def root():
  return {"message":"Hello world"}

@app.get("/health")
def health():
  return {"status":"ok"}


@app.post("/index", response_model=IndexResponse)
def index(req: IndexRequest):
  # 1. Which repo? A bad URL is the client's mistake -> 400.
  try:
    owner, repo, url_branch = parse_repo_url(req.repo_url)
  except ValueError as err:
    raise HTTPException(400, str(err))

  # 2. Which branch? Explicit > in the URL > the repo's default on GitHub.
  branch = req.branch or url_branch or get_default_branch(owner, repo)
  if branch is None:
    raise HTTPException(404, "Repo not found on GitHub (or GitHub unreachable)")

  # 3. Make sure the repo and branch rows exist; reuse a finished index.
  with connect() as conn:
    repo_id = get_or_create_repo(conn, owner, repo, f"https://github.com/{owner}/{repo}")
    branch_id = get_or_create_branch(conn, repo_id, branch)
    _, _, status = get_branch(conn, branch_id)
  if status == "ready":
    return IndexResponse(
      branch_id=branch_id, owner=owner, repo=repo, branch=branch,
      status=status, total_chunks=None, reused=True,
    )

  # 4. Download + chunk + embed. Slow, so no DB connection is held here.
  chunks, files = ingest(to_zip_url(req.repo_url, branch))
  if not chunks:
    raise HTTPException(404, f"Nothing downloaded for branch '{branch}'. Is the repo public?")
  embeddings = embed_data(["search_document: " + c.content for c in chunks])
  for chunk, embedding in zip(chunks, embeddings):
    chunk.embedding = embedding

  # 5. Save everything in one transaction (save_index marks the branch 'ready').
  with connect() as conn:
    save_index(conn, branch_id, files, chunks, EMBEDDING_MODEL_NAME)

  return IndexResponse(
    branch_id=branch_id, owner=owner, repo=repo, branch=branch,
    status="ready", total_chunks=len(chunks), reused=False,
  )


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
  # 1. Load what we need from Postgres, then close the connection.
  with connect() as conn:
    branch = get_branch(conn, req.branch_id)
    if branch is None:
      raise HTTPException(404, "Branch does not exist")
    name, owner, status = branch
    if status != "ready":
      raise HTTPException(409, f"Branch is not indexed yet (status: {status})")

    question_embedding = embed_data(["search_query: " + req.question])[0]
    results = search_chunks(conn, req.branch_id, question_embedding, TopK)
    files = load_files(conn, req.branch_id)

  # 2. Find this conversation's history, or start a new one.
  if req.session_id in sessions:
    session_id = req.session_id
  else:
    session_id = str(uuid.uuid4())
    sessions[session_id] = [{"role": "system", "content": SYSTEM_PROMPT_TEXT}]
  history = sessions[session_id]

  # 3. Ask the model. chat_turn appends the question and answer to history itself.
  response = chat_turn(req.question, history, results, owner, name, files)

  # 4. Send back the answer and the session_id for the next question.
  return ChatResponse(
    answer=response.message.content,
    session_id=session_id,
    prompt_tokens=response.prompt_eval_count,
    output_tokens=response.eval_count,
  )
