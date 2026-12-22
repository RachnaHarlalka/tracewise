# HTTP status codes, properly

Written 2026-12-14, while building the Tracewise ingestion API.
Goal: know which code to send, which code you got back, and why.

---

## 1. What a status code is

Every HTTP response starts with a 3-digit number. It is the server's **one-word summary**
of what happened, before the client even reads the body.

```
HTTP/1.1 202 Accepted          ← status line: code + short reason
Content-Type: application/json
                               
{"accepted": 6}                ← body: the details
```

Clients, browsers, proxies, retry logic and monitoring dashboards all read the **code first**.
A wrong code breaks them, even if the body is perfect. Example: if your API returns
`200` with `{"error": "bad key"}`, the SDK thinks everything went fine.

**Analogy: a restaurant order.**
- **2xx**: "Here's your food." (worked)
- **3xx**: "We moved, go to the other branch." (look elsewhere)
- **4xx**: "You ordered something not on the menu." (**your** mistake, the customer)
- **5xx**: "The kitchen is on fire." (**our** mistake, the restaurant)

The first digit is the family. That single digit already answers the most important
question: **whose fault is it, and should I retry?**

| Family | Meaning | Whose problem | Retry the same request? |
|---|---|---|---|
| 1xx | Informational, "keep going" | — | (rare, you'll almost never handle these) |
| 2xx | Success | nobody | no need |
| 3xx | Redirection, "look elsewhere" | — | follow the new location |
| 4xx | Client error | the **caller** | **no**, fix the request first (except 408, 429) |
| 5xx | Server error | the **server** | **yes**, later, with backoff |

> The retry column is the most practical thing on this page. Your SDK in Phase 2 will use it:
> retry on 5xx and 429, never retry on 400/401/422.

---

## 2. 2xx: success

### 200 OK
"It worked, here is the result."
- The default for a successful `GET`, and for a `POST` that does work and returns a result
  right away (RepoLens `POST /chat` returns the answer: 200).
- **Use when:** the work is done and you are returning the result.

### 201 Created
"It worked, and I created a **new thing**."
- For `POST` that creates a resource. Usually returns the new object and a `Location`
  header pointing to it (`Location: /projects/7`).
- **Example:** `POST /projects` in the Tracewise dashboard creates a project → 201.

### 202 Accepted
"I received it. I will process it **later**. No promise it will succeed."
- For work that is queued, not done. The response usually says how to check on it
  later, or just confirms receipt.
- **Example:** Tracewise `POST /ingest` validates the spans, pushes them to Redis,
  returns 202. The worker saves them afterwards.
- **Why not 200/201?** Those claim the work is finished. With a queue, it isn't yet.

### 204 No Content
"It worked. There is nothing to send back."
- The response has **no body**. Common for `DELETE` and for updates where the client
  doesn't need anything back.
- **Example:** `DELETE /traces/{id}` → 204.

### 206 Partial Content (good to recognise)
"Here is the **part** you asked for." Used for video streaming and resumable downloads
(`Range` header). You won't send it in this project.

**Pick between them:**
```
Is the work finished right now?
├─ no, it's queued ............................ 202
└─ yes
   ├─ did it create a new resource? ........... 201
   ├─ is there nothing to return? ............. 204
   └─ otherwise ............................... 200
```

---

## 3. 3xx: redirection

The client must look somewhere else. Browsers and most HTTP clients follow these
automatically. You met one in Step 3: GitHub's zip URL redirects to `codeload.github.com`,
which is why you needed `follow_redirects=True` in httpx.

| Code | Name | Permanent? | Keeps the method (POST stays POST)? | Typical use |
|---|---|---|---|---|
| 301 | Moved Permanently | yes | not guaranteed (clients may switch to GET) | old URL → new URL, forever |
| 302 | Found | no | not guaranteed | temporary redirect, e.g. after login |
| 307 | Temporary Redirect | no | **yes** | temporary, and the method must not change |
| 308 | Permanent Redirect | yes | **yes** | permanent, and the method must not change |
| 304 | Not Modified | — | — | caching (see below) |

**Why 307/308 exist:** old clients turned a redirected `POST` into a `GET` on 301/302,
silently dropping the body. 307/308 forbid that. For APIs, prefer 307/308.

### 304 Not Modified
"You already have the latest version, use your cached copy."
- The client sends `If-None-Match: "<etag>"` (or `If-Modified-Since`); if nothing changed,
  the server answers 304 with **no body**. Saves bandwidth.
- You'll see it in the browser's network tab for Next.js assets.

---

## 4. 4xx: the caller made a mistake

The request is wrong. Sending it again unchanged will fail again.
**The body should explain what to fix.** FastAPI does this with `{"detail": "..."}`.

### 400 Bad Request
"I can't make sense of this request."
- The generic "your request is wrong" code. Use it when no more specific 4xx fits.
- **Example:** RepoLens `POST /index` with `repo_url: "not a url"` → 400
  "Not a GitHub repo URL".

### 401 Unauthorized (really means "unauthenticated")
"I don't know **who you are**."
- Missing, wrong or expired credentials. The fix: send a valid key or log in.
- Should include a `WWW-Authenticate` header saying how to authenticate
  (`WWW-Authenticate: Bearer`).
- **Example:** Tracewise `POST /ingest` with no `Authorization` header, or a key that
  isn't in `projects` → 401.
- The name is a historical mistake: it's about **authentication** (identity), not permission.

### 403 Forbidden
"I know who you are, and you're **not allowed** to do this."
- Valid credentials, but no permission. Logging in again won't help.
- **Example (future):** RepoLens's key is valid, but it tries to read traces of a different
  project → 403.

### 404 Not Found
"That thing doesn't exist (here)."
- Unknown URL, or an unknown ID in the URL/body.
- **Example:** RepoLens `POST /chat` with a `branch_id` that doesn't exist → 404.
- **Security note:** some APIs return 404 instead of 403 on purpose, so they don't
  reveal that a private resource exists. GitHub does this for private repos.

### 405 Method Not Allowed
"That URL exists, but not with this method."
- `GET /ingest` when only `POST` is defined. FastAPI returns this automatically.
- Must include an `Allow` header listing the valid methods (`Allow: POST`).

### 408 Request Timeout
"You took too long to send the request." Rare in APIs. Safe to retry.

### 409 Conflict
"Your request is valid, but it **clashes with the current state**."
- The data is fine; the timing or state isn't.
- **Example:** RepoLens `POST /index` while that branch is already `indexing` → 409.
  Also: `POST /chat` on a branch that isn't `ready` yet → 409.
- Other classic uses: creating a user whose email already exists; editing a record someone
  else changed in the meantime.

### 410 Gone
"It **used to** exist, and it's deleted for good." Stronger than 404.
- **Example (future):** a trace removed by the retention policy → 410.

### 413 Content Too Large (formerly "Payload Too Large")
"Your request body is too big."
- **Example (future):** an SDK sends a 50 MB batch; Tracewise caps batches → 413.
  The SDK should split the batch, not retry it as is.

### 415 Unsupported Media Type
"I don't understand that format."
- Sending XML, or forgetting `Content-Type: application/json`, to a JSON API.

### 422 Unprocessable Content (formerly "Unprocessable Entity")
"I understood the format, but the **content is invalid**."
- The JSON parsed fine, but a field is missing, the wrong type, or out of range.
- **FastAPI returns 422 automatically** when the body doesn't match your Pydantic model,
  with a list of exactly which fields failed:
  ```json
  {"detail": [{"loc": ["body", "spans", 3, "id"], "msg": "Input should be a valid UUID", "type": "uuid_parsing"}]}
  ```
- **Example:** Tracewise `POST /ingest` where one span has `"id": "abc"` or
  `"start_time": "yesterday"` → 422.

### 429 Too Many Requests
"Slow down, you've hit the rate limit."
- Usually comes with `Retry-After: 30` (seconds). **Retry after waiting.**
- **Example:** unauthenticated GitHub API calls are limited to 60/hour; RepoLens's
  `list_issues` would get 429 (GitHub also uses 403 for rate limits; check the body).

---

## 5. 5xx: the server failed

The request may have been fine; the server couldn't handle it. **Retrying later can work.**
Never use a 5xx for the caller's mistake: it sends people debugging the wrong side.

### 500 Internal Server Error
"Something broke on our side, unexpectedly."
- An unhandled exception. FastAPI returns 500 for any exception you don't catch.
- **Rule:** a 500 means a bug or an unhandled case. Expected failures should get a
  specific code instead.
- **Example:** if Ollama is down and RepoLens doesn't catch the connection error, `/chat`
  returns 500. Better: catch it and return 503 with a clear message.

### 501 Not Implemented
"This server doesn't support that at all (yet)." Rare in your own APIs.

### 502 Bad Gateway
"I'm a middleman, and the server **behind me** sent back garbage or nothing."
- Comes from proxies/load balancers (nginx, Vercel, Cloudflare) when your app crashes or
  returns an invalid response.

### 503 Service Unavailable
"I'm temporarily unable to handle requests. Try again later."
- Overloaded, in maintenance, or a dependency is down. Often with `Retry-After`.
- **Example:** Tracewise `POST /ingest` can't reach Redis → 503 (the SDK keeps the
  batch and retries). RepoLens with Ollama down → 503.

### 504 Gateway Timeout
"I'm a middleman, and the server behind me **took too long**."
- **Example:** if a proxy sat in front of RepoLens with a 30 s timeout, a slow
  `/index` (minutes of embedding) would come back as 504. That's why the Next.js UI calls
  FastAPI directly (ADR 0005) and why long jobs belong in a queue with 202.

---

## 6. The confusing pairs

| Pair | The difference in one line |
|---|---|
| **400 vs 422** | 400: I can't parse or make sense of the request at all. 422: it parsed, but the values are invalid. (FastAPI uses 422 for all body validation; many APIs just use 400 for everything. Both are acceptable if consistent.) |
| **401 vs 403** | 401: who are you? 403: I know who you are, and the answer is no. |
| **403 vs 404** | 403 admits the thing exists. 404 can hide that it exists. |
| **404 vs 410** | 404: not here (maybe never was). 410: was here, deleted permanently. |
| **409 vs 422** | 422: the data itself is wrong. 409: the data is fine, the current state blocks it. |
| **200 vs 201 vs 202 vs 204** | done + result / done + created / not done yet, queued / done + nothing to return. |
| **500 vs 503** | 500: unexpected bug. 503: known temporary condition, come back later. |
| **502 vs 503 vs 504** | 502: the server behind the proxy answered badly. 503: the server says it's unavailable. 504: the server behind the proxy didn't answer in time. |
| **301/302 vs 307/308** | Same idea; 307/308 guarantee the method and body are kept. |

---

## 7. How to choose a code (decision path)

```
Did it work?
├─ yes ─────────────── see 2xx tree (200 / 201 / 202 / 204)
└─ no
   ├─ is it the CALLER's fault? (fixing the request would make it work)
   │   ├─ no / bad credentials ................................. 401
   │   ├─ valid credentials, not allowed ......................... 403
   │   ├─ thing doesn't exist .................................... 404
   │   ├─ wrong HTTP method ...................................... 405
   │   ├─ body too big ........................................... 413
   │   ├─ wrong format (not JSON) ................................ 415
   │   ├─ JSON fine, field values invalid ........................ 422
   │   ├─ request valid, current state blocks it ................. 409
   │   ├─ too many requests ...................................... 429
   │   └─ anything else wrong with the request ................... 400
   └─ is it the SERVER's fault? (the same request could work later)
       ├─ a dependency is down / overloaded (expected) ........... 503
       └─ unexpected crash ....................................... 500
```

---

## 8. In this project

### RepoLens (today)
| Endpoint | Situation | Code |
|---|---|---|
| `POST /index` | indexed (or reused) | 200 |
| `POST /index` | bad URL | 400 |
| `POST /index` | repo not on GitHub | 404 |
| `POST /index` | branch already indexing | 409 |
| `POST /chat` | answered | 200 |
| `POST /chat` | unknown `branch_id` | 404 |
| `POST /chat` | branch not `ready` | 409 |
| any | missing/invalid body field | 422 (FastAPI) |
| `POST /chat` | Ollama down (not caught today) | 500, better 503 |

### Tracewise ingestion API (to build)
| Situation | Code | SDK should... |
|---|---|---|
| batch accepted and queued | 202 | drop the batch from its buffer |
| no / unknown API key | 401 | stop and log "bad key" (retrying won't help) |
| a span fails validation | 422 | log and drop the batch (retrying won't help) |
| batch too big | 413 | split it and resend |
| too many requests | 429 | wait `Retry-After`, then retry |
| Redis down | 503 | keep the batch, retry with backoff |
| bug in the API | 500 | retry a few times, then drop |

This table is basically the SDK's error-handling design (the Wed 23 Dec design doc).

---

## 9. In FastAPI

```python
from fastapi import FastAPI, HTTPException, status

app = FastAPI()

# Set the success code on the route (default is 200)
@app.post("/ingest", status_code=status.HTTP_202_ACCEPTED)
def ingest(batch: IngestBatch):          # body invalid → FastAPI returns 422 by itself
    ...

# Return an error code by raising
raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid API key",
                    headers={"WWW-Authenticate": "Bearer"})
```
- `status.HTTP_409_CONFLICT` and friends are named constants: easier to read than bare
  numbers.
- Any exception you don't catch becomes a **500**.
- Keep services free of `HTTPException`: raise your own errors (`AlreadyIndexing`) and map
  them to codes in one place (see the RepoLens refactor note).

---

## 10. Cheat sheet

| Code | Short name | One line |
|---|---|---|
| 200 | OK | done, here's the result |
| 201 | Created | done, new thing created |
| 202 | Accepted | received, will process later |
| 204 | No Content | done, nothing to return |
| 301 / 308 | Moved Permanently / Permanent Redirect | it lives elsewhere now, forever |
| 302 / 307 | Found / Temporary Redirect | go elsewhere for now |
| 304 | Not Modified | use your cached copy |
| 400 | Bad Request | your request is wrong |
| 401 | Unauthorized | who are you? |
| 403 | Forbidden | you're not allowed |
| 404 | Not Found | doesn't exist |
| 405 | Method Not Allowed | wrong verb for this URL |
| 409 | Conflict | valid, but clashes with current state |
| 410 | Gone | deleted for good |
| 413 | Content Too Large | body too big |
| 415 | Unsupported Media Type | wrong format |
| 422 | Unprocessable Content | parsed, but values invalid |
| 429 | Too Many Requests | slow down, retry later |
| 500 | Internal Server Error | our bug |
| 502 | Bad Gateway | the server behind the proxy answered badly |
| 503 | Service Unavailable | temporarily down, retry later |
| 504 | Gateway Timeout | the server behind the proxy was too slow |

---

## 11. Self-quiz

1. The SDK sends a batch with a valid key, but the body is `{"spans": "hello"}`. Code?
2. Two dashboard users rename the same project at once; the second save is based on stale
   data. Code?
3. The ingestion API is up but Redis is down. Code, and what should the SDK do?
4. `DELETE /traces/{id}` succeeded. Code?
5. A logged-in user opens another team's trace. Which two codes could you return, and why
   might you pick the second?
6. Why is returning `200 {"error": "invalid key"}` a bad idea?
7. A `POST` gets a 302 and the client re-sends it as a `GET`. Which code should the server
   have used?

<details>
<summary>Answers</summary>

1. **422**: it's valid JSON, but `spans` should be a list of span objects.
2. **409**: the request itself is valid, but it conflicts with the current state.
3. **503**: a temporary server-side problem. The SDK keeps the batch and retries with backoff.
4. **204** (or 200 if you return something).
5. **403** (you're not allowed) or **404** (pretend it doesn't exist, so you don't reveal it).
   404 hides that the trace exists.
6. Every client, retry logic and dashboard reads the code first: they'd treat a failure as
   a success, and the SDK would drop data thinking it was saved.
7. **307** (or 308 if permanent): they guarantee the method and body are kept.

</details>

---

**Sources to go deeper:** MDN "HTTP response status codes" (clear, per-code pages);
RFC 9110 section 15 (the official definitions, where 413 and 422 got their new names).
