# Learning log

One entry per step. Write it yourself, in your own words — that's the point.

## Template
### Phase X, Step Y — <title> (date)
- What I built:
- New concept, explained simply:
- What confused me / what broke:
- How I fixed it:
- Question I still have:

### Phase 1, Step 1 — First LLM call (2026-10-13)
- What I built: `apps/repolens/experiments/step01_first_call.py`, my first call to a local model. Ollama runs the open-source llama3.2:3b model, my script sends one simple prompt over HTTP, and prints the answer, input tokens, output tokens and duration in seconds.
- New concept, explained simply: Temperature controls how the model picks the next token. At temperature 0 it always takes the most likely token, so there is no randomness and the same prompt gives the same answer. In my runs, 3 runs at temp 0 gave identical text with the same output tokens (405), while 2 runs at temp 1 gave different answers (364 and 375 tokens). Consistent does not mean correct: a wrong answer can repeat every time. I use temp 0 when I want repeatable results, e.g. for evals.
- What confused me / what broke: Formatting and syntax mistakes (a set instead of a dict in a print, `json.dumps` on a pydantic object). Also a missing-import warning in the editor, a connection error when Ollama wasn't running, and a 404 from a typo in the model name.
- How I fixed it: Read the last line of each error. Created a venv and installed `ollama`; started the Ollama app; fixed the model name to match `ollama list`; used `model_dump_json(indent=4)` and a colon in the dict.
- Question I still have: How high can temperature go before output turns to nonsense, and does Ollama cap it?

### Phase 1, Step 2 — Chat loop with history (2026-10-15)
<!-- DRAFT from our chat. Edit into your own words. -->
- What I built: a terminal chat loop (`experiments/step02_chat_loop.py`, then split into the `src/repolens/` package: `config`, `llm`, `chat`, `cli`). It keeps a `messages` list with a system prompt, sends it each turn, and prints the reply and token counts.
- New concept, explained simply: the model is stateless. It remembers nothing between calls, so "memory" is my app resending the whole history every time. Roles: system (developer rules), user, assistant. Because history is resent, input tokens grow each turn (35 -> 58 in my test) and eventually hit the context window.
- What confused me / what broke: `RecursionError`. I defined my own `chat()` after `from ollama import chat`, so the later definition replaced the import and my function called itself forever. Also `user_input.lower` without `()` so `quit` never worked.
- How I fixed it: renamed my function (`chat_turn`) so it no longer shadows the import; called `.lower()`. Appended the user message to history only after the call succeeds, so a failed call leaves no dangling message.
- Question I still have: what do I drop first when history gets too long for the context window?

### Phase 1, Step 3 — Download repo + chunking (2026-10-22)
<!-- DRAFT from our chat. Edit into your own words. -->
- What I built: `ingest.py` downloads a public GitHub repo as a zip (following the redirect), keeps useful files (extension allow-list, skip lists, decode as UTF-8), and `chunking.py` splits each file into overlapping groups of lines. Each `Chunk` stores `path`, `start_line`, `end_line`, `content`. On this repo: 16 files, 76 chunks.
- New concept, explained simply: RAG. Indexing is done once (download, filter, chunk, later embed). Then per question: retrieve the few relevant chunks, put them in the prompt, and the model answers from them. We chunk because retrieval works on pieces and the model can't read everything. Small chunks are precise but cut ideas in half; big chunks keep ideas whole but add noise. Overlap repeats the edge lines so a cut idea still appears whole in one chunk.
- What confused me / what broke: `follow_redirects` and `io.BytesIO` (a zip URL redirects, and `ZipFile` needs a file-like object, not raw bytes); `.decode` (bytes vs text); `append` vs `extend` (list of lists); relative paths depend on where I run the script; a chunk function that got a string instead of lines silently chunked characters; `return` inside the loop returned after the first file.
- How I fixed it: `follow_redirects=True`; wrapped bytes in `BytesIO`; decoded to `str`; used `extend` for a flat list; wrote a 10-line check with expected ranges (1-4, 3-6, 5-8, 7-10) that caught the bugs; moved `return` after the loop.
- Question I still have: what chunk size and overlap work best for code, and how do I know?

### Phase 1, Step 4 — Embeddings + similarity search (2026-10-22)
<!-- DRAFT from our chat. Edit into your own words. -->
- What I built: `embeddings.py` (batched `embed_data` through `nomic-embed-text`, plus my own `cosine_similarity`) and `retrieval.py` (`search`: embed the question, score every chunk, return the top-k as `(score, chunk)`). `cli.py` now indexes the repo once at startup, and `chat.py` retrieves chunks and builds the prompt (Step 5 in progress).
- New concept, explained simply: an embedding is a vector (768 numbers) for a whole text, produced by a separate pre-trained model. Texts with similar meaning get nearby vectors, because the model learned from words used in similar contexts. Cosine similarity compares the direction of two vectors (1 = same, 0 = unrelated, higher = closer). Chunks are embedded once at indexing time; per question I only embed the question, compare it with every chunk vector, and take the highest scores. Both sides must use the same embedding model. This is the Retrieve step of RAG.
- What confused me / what broke: a dataclass field with no default after one with a default; used `x["similarity"]` on a dataclass instead of `x.similarity`; `embed` returns a list of vectors even for one string (needed `[0]`); storing the score on each chunk meant the next search overwrote it; a vague question ("which AI model does it use?") retrieved the wrong chunks, so the model said "I don't know".
- How I fixed it: gave the field a default, used attribute access, took `[0]`, and kept `(score, chunk)` pairs inside `search` so nothing is mutated. For the vague question, a more specific wording retrieved the right chunk. A wrong answer can be a retrieval failure, not a model failure.
- Question I still have: how do I handle follow-up questions like "which model does it use?" when only the latest message is embedded?

### Phase 1, Step 6 — Tool calling (2026-11-19)
<!-- DRAFT from our chat. Edit into your own words. -->
- What I built: three tools in `tools.py`. `search_code` searches for a text in all the files and returns the matching lines with file path and line number, so the LLM can run `read_file` on a promising file. `read_file` reads a given file end to end, up to a character limit. `list_issues` lists the open issues of the repo (owner/repo come from my code, not from the LLM). In `chat_turn` I loop: call the LLM, and if the response has tool calls, run them, add the results to the message list and call the LLM again. If there are no tool calls, I return the answer. I also added trace files (one JSON per question) and a `Sources:` line built by my code.
- New concept, explained simply: In RAG the LLM answers only from the retrieved chunks, but what if the answer isn't there? So we give it tools. We describe what each tool can do and what arguments it needs, and the LLM decides which one to call. It never runs anything itself: it asks, my code runs the tool and gives the result back, and the LLM answers from that. A max round limit (`MAX_ROUND`) stops a model that keeps calling tools and never answers.
- What confused me / what broke: (1) The tool message content was an int, which gave a pydantic validation error. (2) For "what is the repo about, and list its issues" the small model wrote the tool calls as text and made up the results, so nothing actually ran. (3) After a tool result the model often replied with only a `Sources:` line and no answer. The main cause overall: the model is small, and my prompt rules were not clear enough on what to do. Small models make more mistakes than big ones.
- How I fixed it: (1) `str(result)`. (2) Added a rule "make a real tool call, never write it as text" and read the traces to confirm. It still fails on questions with two parts, which I'm leaving for evals. (3) Replayed the failing trace changing one thing at a time (the tool message, the context, the system prompt), and found the "write a Sources line" rule in the prompt was the cause. I removed it and now build the sources in code from what actually ran. Lesson: guard rails in code beat prompt rules, and traces show what really happened.
- Question I still have: how do I detect and handle a model that fakes tool calls in text, and how often does it happen? (Phase 4 evals could measure it.)

### Phase 1, Step 7 — API + Postgres/pgvector (2026-12-01)
<!-- DRAFT from our chat, built from my answers. Edit into your own words. -->
- What I built: Postgres + pgvector in Docker Compose, a schema (repos → branches → files, chunks with a `vector(768)` embedding), a `db.py` layer that holds all SQL, and two FastAPI endpoints. `POST /index` takes a repo URL (and optional branch), works out the branch (request → URL → GitHub default), creates the repo and branch rows, claims the branch for indexing, then downloads, chunks and embeds, and saves files + chunks + `ready` in one transaction. It returns the `branch_id`. `POST /chat` takes that `branch_id`, a question and an optional `session_id`.
- New concept, explained simply: pgvector lets Postgres store embeddings and search them by distance (`<=>`, cosine), so indexing is done once and survives restarts; only the question is embedded per chat. In `/chat` I first check the branch exists (404) and is `ready` (409), because if it isn't indexed its embeddings aren't in the database. Then I embed the question, take the top-K closest chunks of that branch only (`WHERE branch_id`), augment the prompt with them and send it to the LLM. If the LLM asks for a tool, my code runs it and sends the result back. The session (in memory for now) keeps the history; a new session starts with the system prompt, and the `session_id` goes back to the client.
- What confused me / what broke: (1) Docker setup: port 5432 already taken, typos in the env names, and the schema not running because the volume was already initialised. (2) A failed index left the branch stuck in `queued` forever, so `/chat` kept saying "not indexed yet". Fixing that showed a second problem: two requests at once could both index the same branch.
- How I fixed it: (1) mapped to port 5433, fixed the env names to `POSTGRES_*`, and ran `docker compose down -v` so the init script runs on an empty volume. (2) Set `indexing` before the slow work and `failed` (with the reason) in an `except`, re-raising so the client still sees the error. For two requests, the check and the set became one atomic `UPDATE ... WHERE status NOT IN ('indexing','ready') RETURNING id`: a row back means I won the job, `None` means someone else has it.
- Known limitations: sessions are in memory and not tied to a branch; a crash mid-index leaves `indexing` forever; a `ready` branch is never refreshed (`commit_sha` unused); `load_files` loads the whole repo per question.
- Question I still have: TODO
