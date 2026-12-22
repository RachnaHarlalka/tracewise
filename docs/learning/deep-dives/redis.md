# Redis, properly

Written 2026-12-17, while adding the Redis queue between the Tracewise ingestion API and the worker.
Goal: know what Redis is, how a Redis list works as a queue, and how to not lose data with it.

---

## 1. What Redis is

Redis is a **database that keeps everything in memory (RAM)**. You store values under
**keys** (names), and you change them with short commands like `SET`, `GET`, `LPUSH`.

Because it lives in RAM, reads and writes take **well under a millisecond**. Postgres has to
plan queries, manage transactions and write to disk, so it's slower per operation, but it
can do much more.

**Analogy: a whiteboard next to a filing cabinet.**
- **Postgres** is the filing cabinet: organised, permanent, searchable, slower to use.
- **Redis** is the whiteboard by the door: super fast to write on and read from, great for
  things in transit, but small, and it can be wiped if you're careless.

People use Redis for:
- **Queues**: hand work from one process to another. *This is our use.*
- **Caches**: keep the result of a slow query for a few minutes.
- **Counters and rate limits**: "how many requests did this API key send this minute?"
- **Sessions**: who is logged in.

> Redis isn't a replacement for Postgres. In Tracewise, Redis holds batches for a few
> seconds; Postgres keeps traces forever.

---

## 2. Keys and value types

Everything in Redis is `key → value`. Keys are strings, are **case-sensitive** (`ingest` ≠
`Ingest`) and live in one flat space (no tables). By convention people use colons to fake
folders: `tracewise:ingest`, `user:42:session`.

The value has a **type**. The type decides which commands work on it.

| Type | What it is | Example use | Commands start with |
|---|---|---|---|
| String | one value (text, number, JSON) | cache, counter | `SET`, `GET`, `INCR` |
| List | ordered list, duplicates allowed | **queue** | `L…` / `R…` |
| Hash | small dictionary of field → value | one user's profile | `H…` |
| Set | unordered, unique items | "who's online" | `S…` |
| Sorted set | unique items, each with a score | leaderboard, scheduled jobs | `Z…` |
| Stream | append-only log with consumer groups | a heavier, built-in queue | `X…` |

Useful commands for any key:

```
SET greeting "hello"     → OK
GET greeting             → "hello"
TYPE greeting            → string
EXISTS greeting          → (integer) 1
EXPIRE greeting 60       → key deletes itself in 60 s
TTL greeting             → seconds left
DEL greeting             → (integer) 1
KEYS *                   → every key (fine locally, blocks a big server, use SCAN there)
```

Redis **doesn't check** what's inside a value. You saw this in the Try: broken JSON was stored
happily. Validation is the job of whoever writes to Redis, in our case the API.

---

## 3. Lists, in detail

A Redis list is a sequence with a **left end** (the head) and a **right end** (the tail).

```
LPUSH adds here →  [ c , b , a ]  ← RPUSH adds here
LPOP takes here ←                 → RPOP takes here
```

| Command | Does |
|---|---|
| `LPUSH key v1 v2` | add to the left (v2 ends up leftmost) |
| `RPUSH key v` | add to the right |
| `LPOP key` / `RPOP key` | remove and return from the left / right |
| `LLEN key` | how many items |
| `LRANGE key 0 -1` | read all items, left to right, **without removing** |
| `LTRIM key 0 999` | keep only items 0..999, drop the rest |
| `LREM key 1 v` | remove one copy of value `v` |

Rules you met in the Try:
- **Missing key = empty list.** `LLEN typo` returns 0, not an error. A typo in a queue
  name fails silently.
- **Empty list = deleted key.** Pop the last item and the key disappears.
- **Duplicates are allowed.** The same batch pushed twice is stored twice.

### Queue vs stack

| Push with | Pop with | Behaves like | Order |
|---|---|---|---|
| `LPUSH` | `RPOP` | **queue** | first in, first out (FIFO) |
| `RPUSH` | `LPOP` | **queue** | FIFO (same thing, mirrored) |
| `LPUSH` | `LPOP` | stack | last in, first out (LIFO) |

For a work queue you want FIFO: with a stack, the oldest batches can wait forever while new
ones keep jumping ahead (**starvation**).

---

## 4. Waiting for work: blocking pops

A worker needs to "take the next batch, or wait until there is one". With plain `RPOP`
you'd have to ask over and over in a loop (**polling**): it wastes CPU when the queue is
empty and adds delay when it isn't.

`BRPOP` is the **b**locking version: if the list is empty, Redis holds the connection open
and answers the moment something arrives.

```
BRPOP ingest 5      → wait up to 5 s; returns [key, value], or nil after 5 s
BRPOP ingest 0      → wait forever
```

Try it with two terminals:

```
# terminal 1                      # terminal 2
BRPOP demo 0
(waits...)                        LPUSH demo "hi"
1) "demo"
2) "hi"
```

**Several workers are safe.** If three workers all `BRPOP` the same list, each item goes to
**exactly one** of them. Redis runs commands one at a time (single-threaded), so two pops
can never grab the same item. This is how you scale: start more workers.

> A short timeout (for example 5 s) is usually better than 0: the worker wakes up regularly,
> so it can notice a shutdown signal and exit cleanly.

---

## 5. The crash problem: reliable queues

`BRPOP` **removes** the item before your worker has done anything with it:

```
1. worker: BRPOP → gets batch 17 (Redis no longer has it)
2. worker: INSERT into Postgres...
3. worker crashes (bug, Postgres down, laptop sleeps)
→ batch 17 is gone. It was in the worker's memory only.
```

That breaks the promise of the 202. The fix is to **move, not pop**:

```
BLMOVE ingest ingest:processing RIGHT LEFT 5
```

This atomically takes the oldest item from `ingest` and puts it on a second list,
`ingest:processing`, and returns it to the worker. Then:
- **Success:** the worker saves to Postgres, then `LREM ingest:processing 1 <item>`.
- **Crash:** the item is still in `ingest:processing`. On restart, the worker (or a small
  cleanup job) moves those items back to `ingest` to try again.

(`BLMOVE` exists since Redis 6.2. Older tutorials use `BRPOPLPUSH`, which is the same idea.)

### Batches that always fail: dead-letter list

Some batches will **never** succeed (for example a value Postgres rejects). If you keep
putting them back, the worker loops on them forever (a **poison message**). Common fix:
count attempts, and after N failures move the item to `ingest:dead` and log it. A human
looks at it later. The queue keeps flowing.

### Duplicates are normal

With retries on both sides (SDK retries the HTTP call; the worker re-processes after a
crash), the same spans **will** sometimes arrive twice. Redis can't stop that. The worker
makes it harmless with **idempotent** writes: `INSERT ... ON CONFLICT (id) DO NOTHING`.
This "at-least-once delivery + idempotent writes" pairing is the standard pattern.

> For your first worker, `BRPOP` is fine for learning. Know the gap, then upgrade to
> `BLMOVE` once the happy path works.

---

## 6. Persistence: does Redis survive a restart?

RAM is wiped when a process stops, so Redis can save to disk in two ways:

| Mode | How it works | If Redis crashes, you lose |
|---|---|---|
| **RDB** (snapshots) | every so often, dump the whole dataset to `dump.rdb` | everything since the last snapshot (can be minutes) |
| **AOF** (append-only file) | log every write command to a file, replay on start | about 1 second with the default `appendfsync everysec` |
| none | memory only | everything |

Defaults: RDB snapshots on, AOF **off**. In Docker, the files go in the container's `/data`
folder. Without a **named volume** for `/data`, `docker compose down` removes them with the
container.

Your current `redis` service in `docker-compose.yml` has neither AOF nor a named volume.
That's fine for experiments, but an accepted batch could vanish on a restart. For the real
queue:

```yaml
  redis:
    image: redis:7
    command: ["redis-server", "--appendonly", "yes"]
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
# and add redis_data: under the top-level volumes:
```

---

## 7. Memory limits

Everything has to fit in RAM. When Redis hits its `maxmemory` limit, the
**eviction policy** decides what happens:
- `noeviction` (the default): new writes fail with an error. For a queue this is what you
  want: the API gets an error and replies 503, so the SDK retries later.
- `allkeys-lru` and others: Redis silently **deletes** old keys to make room. Good for a cache,
  **terrible for a queue**: accepted batches would just disappear.

Rule: a Redis used as a queue must never evict. Watch `LLEN`: if it keeps growing, the
workers are too slow (add workers, or find the slow insert).

---

## 8. Atomic commands and transactions

Each single command is **atomic**: it runs fully, with nothing else in between. That's why
`INCR counter` from 100 clients gives exactly +100, and why `BLMOVE` can't lose an item
halfway.

For a few commands together there's `MULTI` … `EXEC` (they run as one block) and Lua scripts.
You won't need them for the queue.

---

## 9. Redis vs other queues

| | Redis list | Redis Stream | RabbitMQ | Kafka | Postgres table as queue |
|---|---|---|---|---|---|
| Setup | trivial | trivial | a new service | heavy | none (already have it) |
| Speed | very fast | very fast | fast | very fast at huge scale | ok |
| Ack after processing | do it yourself (`BLMOVE`) | built in (`XACK`) | built in | built in (offsets) | `SELECT … FOR UPDATE SKIP LOCKED` |
| Keeps history / replay | no | yes | no | yes | yes |
| Good for | simple job queues | queues with acks and groups | complex routing | event streams, many readers | small apps, no extra service |

Why Tracewise uses a Redis list: simplest thing that teaches the idea (buffer between a fast
API and a slower database). Langfuse uses Redis for its ingestion queue too. Kafka is what you'd
reach for at much bigger scale.

---

## 10. In Python (redis-py)

```bash
uv add redis
```

```python
import redis

r = redis.Redis.from_url("redis://localhost:6379/0", decode_responses=True)

r.lpush("demo", "hello")          # returns the new length
r.llen("demo")                    # 1
r.lrange("demo", 0, -1)           # ['hello']
item = r.brpop("demo", timeout=5) # ('demo', 'hello') or None after 5 s
```

Facts worth knowing:
- Without `decode_responses=True` you get **bytes** (`b'hello'`), not `str`.
- `brpop` returns a **tuple `(key, value)`** (it can watch several lists), or `None` on timeout.
- Values are strings. To queue a dict, `json.dumps` it before pushing and `json.loads` it after
  popping.
- If Redis is down, calls raise `redis.exceptions.ConnectionError`.
- There's an async client too: `redis.asyncio`. Use it from `async def` code; use the normal
  one from plain `def` code (FastAPI runs plain `def` routes in a thread pool, so that's fine).
- One `Redis` object holds a **connection pool**. Create it once per process and reuse it;
  don't create one per request.

---

## 11. In this project

```
SDK → POST /ingest → validate → LPUSH tracewise:ingest → 202
                                         │
worker: BRPOP (later BLMOVE) ←───────────┘ → INSERT … ON CONFLICT DO NOTHING → Postgres
```

- **Queue name:** one constant shared by the API and the worker (case-sensitive and fails
  silently, see section 3).
- **Message:** one JSON string per request, carrying `project_id` and the valid traces and spans.
  The worker never sees the API key, so the project has to travel with the batch.
- **Redis down while the API pushes:** catch `ConnectionError`, reply **503**. The batch is
  still the SDK's responsibility, and the SDK retries.
- **Before relying on it:** turn on AOF and a volume (section 6).

---

## 12. Cheat sheet

| Command | Meaning |
|---|---|
| `SET k v` / `GET k` | write / read a string |
| `DEL k`, `EXISTS k`, `TYPE k` | delete, check, show type |
| `EXPIRE k 60`, `TTL k` | auto-delete after 60 s, time left |
| `KEYS *` / `SCAN 0` | list keys (dev only) / list keys safely |
| `LPUSH k v` / `RPUSH k v` | add to left / right |
| `LPOP k` / `RPOP k` | take from left / right |
| `BRPOP k 5` | take from right, wait up to 5 s |
| `BLMOVE src dst RIGHT LEFT 5` | move oldest item to a processing list, wait up to 5 s |
| `LLEN k` | list length (queue backlog) |
| `LRANGE k 0 -1` | read whole list without removing |
| `LREM k 1 v` | remove one copy of `v` |
| `FLUSHALL` | wipe everything (dev only!) |

---

## 13. Self-quiz

1. The API does `LPUSH tracewise:ingest …` and the worker does `BRPOP Tracewise:ingest 5`.
   What happens?
2. Why use `BRPOP` instead of `RPOP` in a `while True` loop?
3. Three workers `BRPOP` the same list. Can two of them get the same batch? Why?
4. The worker pops a batch with `BRPOP`, then crashes before saving it. What's lost, and what
   command fixes this?
5. You run `docker compose down` and `up` again with the current `redis` service. Are the queued
   batches still there? What two changes make them survive?
6. Why is `allkeys-lru` a bad eviction policy for the ingest queue?
7. The SDK retries a batch the API had already accepted. Where do the duplicates get stopped?
8. `r.brpop("demo", timeout=5)` returned `(b'demo', b'{"a": 1}')`. Why bytes, and how do you get a dict?

<details>
<summary>Answers</summary>

1. Nothing fails; the worker waits on an empty list forever while the real queue grows. Keys are
   case-sensitive and a missing key looks like an empty list. Use one shared constant.
2. No busy-looping: `BRPOP` waits inside Redis and returns the instant an item arrives, so less CPU
   and less delay.
3. No. Redis runs one command at a time, so each item goes to exactly one worker.
4. That batch: it was only in the worker's memory. `BLMOVE` to a processing list, and remove it
   from there only after the Postgres insert succeeds.
5. Not reliably: there's no volume, so the files are removed with the container. Add
   `--appendonly yes` and a named volume on `/data`.
6. When memory fills up, Redis would silently delete accepted batches. Use `noeviction`, so pushes fail
   loudly and the API can reply 503.
7. In Postgres: span and trace IDs are primary keys, and the worker inserts with
   `ON CONFLICT (id) DO NOTHING`.
8. The client wasn't created with `decode_responses=True`. Take `item[1]`, then `json.loads` it
   (with `decode_responses=True` you get `str` directly).

</details>

---

**Sources to go deeper:** redis.io docs, "Redis lists" (types section) and the `BLMOVE` command page
("Pattern: Reliable queue"); redis.io "Redis persistence" (RDB vs AOF); redis-py docs
(redis.readthedocs.io). Licence note: since 7.4 Redis isn't plain open source any more; the
community fork **Valkey** is a drop-in replacement with the same commands.
