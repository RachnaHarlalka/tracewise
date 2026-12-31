# Background workers and error handling, properly

Written 2026-12-23, after building the Tracewise worker.
Goal: know what a worker is, and how to decide which errors to handle and how.

---

## 1. Web server vs worker

Both run forever. The difference is **who starts the work**.

| | Web server (the API) | Worker |
|---|---|---|
| Starts work when | a client sends a request (work is **pushed** to it) | it **pulls** the next job from a queue |
| Listens on a port | yes (8001) | no, you can't `curl` it |
| Someone waits for its answer | yes, the client | no (the API already replied 202) |
| Must be fast | yes | no, slow work belongs here |
| Started with | `uvicorn ...` | `python -m worker.main` |

They are separate programs that only talk through Redis. So they can be started, stopped and
scaled separately (3 workers, 1 API), and a crash in one doesn't take down the other.

**Analogy:** the post office counter (API) gives receipts; the delivery van (worker) takes parcels
from the sorting room (Redis) and delivers them (Postgres).

---

## 2. The worker loop

```python
while True:
    item = r.brpop(INGEST_QUEUE, timeout=2)   # wait up to 2 s inside Redis
    if item is None:
        continue                              # nothing came: wait again
    _, raw = item
    msg = json.loads(raw)
    save_data(conn, msg)
```

- `while True` runs forever on purpose: a worker should always be ready.
- It doesn't burn CPU: `brpop` **waits** inside Redis. Idle = one cheap call every 2 s.
  Plain `rpop` would return instantly and spin thousands of times a second.
- The 2 s timeout gives the loop regular moments to notice Ctrl+C or a stop signal.
- redis-py gives up reading after 5 s, so a `brpop` timeout of 5 or more crashes with `TimeoutError`.
- The program only stops when you stop it, or when an error escapes the loop.

---

## 3. Finding where things can go wrong

Go line by line and ask: **does this line touch something outside my code?**

| Line | Touches | Can fail? |
|---|---|---|
| `r.brpop(...)` | Redis over the network | yes: Redis down |
| `json.loads(raw)` | data someone else wrote | yes: broken JSON |
| `save_data(conn, msg)` | Postgres over the network + data | yes: Postgres down, data rejected |
| `_, raw = item` | only your variables | no |

Usual outside things: **networks** (databases, Redis, APIs), **data you didn't create**
(requests, queue messages, files), **disks**.

---

## 4. Deciding what to do: three kinds of failure

| Kind | Example | What to do |
|---|---|---|
| **Temporary**: will work later | Postgres down | wait, then retry the same message |
| **Permanent**: will never work | broken JSON, deleted project, number too big | set aside (dead-letter list), move on |
| **A bug in your code** | typo in a column name | let it crash, fix the code |

**Dead-letter list**: a separate Redis list (`tracewise:ingest:dead`) for messages that can never
succeed. Without it, a **poison message** that always fails would block everything behind it.

**Backoff**: wait longer after each failure (1, 2, 4 ... max 30 s) so you don't hammer a database
that is trying to restart. (Tracewise uses a fixed 5 s for now; backoff is on LATER.md.)

---

## 5. Finding the exception name: make it happen, read the last line

Don't memorise; **trigger the failure and read the traceback's last line**:

```
json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)
```

- Last line = the exception name (here catch `json.JSONDecodeError`) + why.
- Read **up** to the last line pointing into **your** file: that's where it came from.
  Everything below is inside the library.

Ways to trigger: push `'not json'` with `redis-cli`; push a message for project 999;
`docker compose stop tracewise-db` while the worker runs.
Other ways to find names: the library's "Exceptions" docs page, or hovering in VS Code.

**Rule: only catch errors you know how to handle.** `except Exception` hides bugs.
When several errors mean the same thing, catch their parent (`psycopg.IntegrityError`).

---

## 6. Retrying without losing the message

`brpop` **removes** the message before you save it. If the save fails and you do nothing, it only
exists in a variable, and is gone when the worker moves on or crashes.

```python
except psycopg.OperationalError:
    r.rpush(INGEST_QUEUE, raw)       # put it back at the end brpop takes from: it's next
    time.sleep(5)                    # give Postgres time
    try:
        conn = psycopg.connect(DB_URL)   # new connection; the old one is dead
    except psycopg.OperationalError:
        pass                         # still down: next round fails and waits again
```

- `rpush` (not `lpush`): the message goes back to the front of the line, so it's retried before
  newer messages. `lpush` would send it to the back.
- The Redis connection (`r`) is fine; only the Postgres connection (`conn`) is replaced.
- Gap: a crash between pop and save still loses that message. The fix is `BLMOVE` to a
  "processing" list (Redis deep dive, section 5).

---

## 7. At-least-once + idempotent

Retries happen on both sides: the SDK retries when a 202 gets lost, the worker retries after a
failure. So the same data **will** sometimes arrive twice. Instead of preventing duplicates
everywhere, make the **last write** ignore them: IDs from the SDK + `ON CONFLICT (id) DO NOTHING`.
Remove duplicates in one place, at the end.

---

## 8. Self-quiz

1. Why can't you `curl` the worker?
2. The queue is empty. What is the worker doing, and how much CPU does it use?
3. Classify: Postgres down / message with `"project_id": 999` / misspelled column in your INSERT.
4. How do you find the exception name for "Redis is down"?
5. Why does the worker put a message back with `rpush`, not `lpush`?
6. The SDK sends a batch, the 202 is lost, it retries. What ends up in Redis, and in Postgres?

<details>
<summary>Answers</summary>

1. It has no web server and no port; it pulls work from Redis instead of receiving requests.
2. Waiting inside `brpop` for up to 2 s, then again; almost no CPU.
3. Temporary (retry) / permanent (dead-letter) / a bug (let it crash, fix the code).
4. Stop Redis (`docker compose stop redis`) while the worker runs and read the traceback's last line.
5. `brpop` takes from the right; `rpush` puts it back on the right so it's next. `lpush` sends it to the back of the line.
6. Two copies in Redis; one row per span in Postgres, because the IDs match and `ON CONFLICT DO NOTHING` skips the second.

</details>
