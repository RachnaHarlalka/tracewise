# SDK design: the building blocks

Written 2026-12-23, to prepare for docs/architecture/SDK_DESIGN.md.
Read [sdk.md](sdk.md) first (what an SDK is). This file gives you the **tools and options**
behind every question in the design doc. It does not pick for you: each part ends with
"what you decide".

---

## 0. How to think about an SDK design

**Outside in.** First write the code the app developer would *like* to write. Only then ask
"what must happen inside to make that work?"

**Follow one span on its journey:**

```
app code opens a span → span is finished → waits in a buffer → background thread
picks it up → sent in a batch over HTTP → API says 202 (done) or fails (retry or drop)
```

Every section of the design doc is one stop on this journey. For each stop, ask:
*what can go wrong here, and how does the app stay safe?*

**Analogy: a postal system.** The app drops letters (spans) in a mailbox and walks on.
The mailbox (buffer) holds them. A postman (background thread) collects them on a schedule and
drives them to the post office (API). If the road is closed, he tries again later. If the
mailbox is full, something has to give, but the person posting never waits in line.

---

## 1. Ways to mark "this block of code is a span"

Python gives you three common shapes. Real SDKs often offer two of them.

### a) Explicit start / end calls

```python
s = start_thing("retrieve")
do_work()
end_thing(s)
```

- Easy to understand, works anywhere.
- **Risk:** if `do_work()` raises, `end_thing` never runs, and the span is never finished.
  You'd need `try/finally` every time.

### b) Context manager (`with` block)

A context manager is any object with two methods: `__enter__` (runs at the start of the
`with` block) and `__exit__` (runs at the end, **always**, even if an exception happened).

```python
class Timer:
    def __enter__(self):
        print("start")
        return self                    # this is what `as t` receives
    def __exit__(self, exc_type, exc, tb):
        print("end, error was:", exc)  # exc is None if no error
        return False                   # False = let the exception keep going

with Timer() as t:
    do_work()
```

Key facts:
- `__exit__` gets the exception (if any) as its three arguments. That's how a span can
  record `status="fail"` and `failed_reason` automatically.
- If `__exit__` returns `True`, the exception is **swallowed** (hidden). Returning
  `False`/`None` lets it continue to the caller.
- Shortcut: `contextlib.contextmanager` turns a generator function into a context manager
  (`yield` marks the "body runs here" point).

### c) Decorator

Wraps a whole function, so the function call is the span.

```python
import functools

def logged(fn):
    @functools.wraps(fn)               # keeps fn's name and docstring
    def wrapper(*args, **kwargs):
        print("calling", fn.__name__)
        return fn(*args, **kwargs)
    return wrapper

@logged
def retrieve(question): ...
```

- Least code for the app developer: one line.
- Can capture the arguments (input) and return value (output) automatically.
- Only works when the span is exactly one function. Doesn't fit "half of a function".

### Important trap: the app's errors are not the SDK's errors

If RepoLens's code raises inside a span, the span should **record** it, then let it continue.
Swallowing it would change how the app behaves, and that breaks the rule *"tracing must
never change the app"*. Compare: errors **from the SDK itself** must be swallowed (section 8).

**What you decide:** which shape(s) the Tracewise SDK offers, and why.

---

## 2. How a span finds its parent

RepoLens: `chat` contains `retrieve` and `llm_call`. The `llm_call` span needs
`parent_span_id = chat.id`. Two ways:

### a) Explicit: the developer passes the parent

```python
chat = start_span("chat")
retr = start_span("retrieve", parent=chat)
```

- Simple to build, nothing hidden.
- Annoying: the parent object must be passed through every function in the app.

### b) Implicit: the SDK remembers "the current span"

The SDK keeps track of which span is open right now. A new span becomes its child.
When a span ends, the "current" goes back to its parent. That is a **stack**:

```
open chat      → stack: [chat]
open retrieve  → stack: [chat, retrieve]   retrieve.parent = chat
close retrieve → stack: [chat]
open llm_call  → stack: [chat, llm_call]   llm_call.parent = chat
```

Where to store "current span"? A plain global variable breaks when two requests run at
the same time (two users chatting with RepoLens): they'd see each other's spans.
Python's answer is **`contextvars`**:

```python
from contextvars import ContextVar

current = ContextVar("current", default=None)

token = current.set("chat")    # set it, keep a token
current.get()                  # "chat"
current.reset(token)           # go back to the value before set()
```

Key facts:
- Each thread has its own value; so does each `asyncio` task. Two requests don't clash.
- `set` returns a **token**; `reset(token)` restores the previous value. That's the
  "pop the stack" step.
- A new thread you start yourself begins with a **fresh, empty** context. It does not
  see the caller's current span.

**What you decide:** explicit, implicit, or implicit with an optional explicit override.

---

## 3. Traces vs spans in your API

Your `/ingest` already accepts two lists, `traces` and `spans`. Facts from `schemas.py`
that shape the SDK:

- A **trace** needs `id`, `status`, `start_time`, and `end_time` (required). It has
  optional `name`, `input`, `output`, `session_id`, `metadata`.
- A **span** needs `id`, `name`, `trace_id`, `status`, `start_time`, `end_time`.
- So a trace **can't be sent until it has ended**, just like a span.

Questions this raises:
- What starts a trace? Is it a separate call, or does "the first span with no parent"
  create one?
- Who sets the trace's input/output/status? Can it copy them from the top span?
- Can spans be sent before their trace? (Your worker writes them to Postgres. Does the
  table have a foreign key from spans to traces? If yes, order matters.)

**What you decide:** how a trace is created and ended from the developer's point of view.

---

## 4. Filling in the data: IDs, times, values

### IDs
`uuid.uuid4()` makes a random ID on the client. No server round trip is needed, so a
child can know its parent's ID instantly. That's why your API takes IDs instead of creating them.

### Time
- Wall-clock time for `start_time`/`end_time`: `datetime.now(timezone.utc)`. Always
  UTC, so timestamps from different machines line up.
- `time.perf_counter()` is the accurate stopwatch for *durations*, but it isn't a date.
  Your API stores start and end, so duration = end − start.

### Turning it into JSON
`json.dumps` **cannot** handle `UUID` or `datetime` objects. They need converting first:
`str(uuid)`, `dt.isoformat()`. Pydantic's `model_dump(mode="json")` does it for you.

`input` / `output` are `Any`. What if the app passes something that isn't JSON-able
(a custom object, bytes, a huge string)? Options: convert with `str()`, drop the field,
or cut it to a maximum length. **It must never raise into the app.**

**What you decide:** which fields the SDK fills in automatically, which the developer gives,
and what happens to values that can't be turned into JSON.

---

## 5. The buffer

A finished span goes into a buffer. The app thread **puts**, the background thread **takes**.
This is the classic **producer–consumer** pattern.

Python's `queue.Queue` is made for this and is thread-safe (no locks needed by you):

```python
import queue

q = queue.Queue(maxsize=1000)  # 0 = no limit
q.put_nowait(item)             # raises queue.Full instead of waiting
q.get(timeout=1.0)             # waits up to 1 s, then raises queue.Empty
```

- `put()` with no `nowait` **waits** when full. That's blocking the app, which breaks rule #1.
- A list + `threading.Lock` also works, but you'd write the safety yourself.

### When to send a batch (trigger)
| Trigger | Good | Bad |
|---|---|---|
| Every N spans | big, efficient batches when busy | a quiet app may wait forever |
| Every T seconds | spans never sit long | many tiny requests when busy |
| Whichever comes first | both benefits | slightly more logic |

### When the buffer is full (Tracewise is down for a long time)
| Option | Effect |
|---|---|
| Block the app | never acceptable here |
| Drop the **new** span | simplest (`put_nowait` + catch `queue.Full`) |
| Drop the **oldest** span | keeps the most recent data, more code |
| No limit | memory grows until the app crashes. Worst choice |

Dropping is fine because traces are **useful, not critical**. Losing a few is better than
hurting the app. Log a warning when it happens.

**What you decide:** buffer type, max size, send trigger(s), and the full-buffer rule.

---

## 6. The background thread

```python
import threading

t = threading.Thread(target=loop_forever, daemon=True)
t.start()
```

Key facts:
- **Daemon thread** (`daemon=True`): Python does not wait for it at exit; it is killed.
  A **non-daemon** thread with an endless loop means the program **never exits**.
- So with a daemon thread, spans still in the buffer are **lost at exit** unless you flush.
- **`atexit.register(fn)`** runs `fn` when Python exits normally. It's the usual place to
  call flush. It does **not** run on a hard kill (`kill -9`) or on a crash in C code.
- **Flush** = take everything in the buffer and send it now, then return. Give it a
  timeout: shutdown must not hang for minutes if the API is down.
- One background thread is enough. Sending is slow (network), recording is fast.
- When to start the thread: when the SDK client is created, or lazily on the first span.

**What you decide:** thread lifetime, how flush works, what shutdown does and how long it may take.

---

## 7. Sending over HTTP

- Library: `httpx` (or `requests`). One client object reused: it keeps the connection open.
- **Always set a timeout** (e.g. a few seconds). With no timeout, a stuck server can
  freeze the background thread forever.
- What each answer means for the SDK (from the [HTTP deep dive](http-status-codes.md)):

| Answer | Meaning | SDK action |
|---|---|---|
| 202 | handed over | done, forget the batch |
| 401 | wrong API key | don't retry; log loudly (every batch will fail) |
| 422 | bad data | don't retry; log and drop the batch |
| 429 | too many requests | retry later (respect `Retry-After` if sent) |
| 5xx, timeout, connection refused | server or network problem | retry later |

### Retry with backoff
Wait longer after each failure: 1 s, 2 s, 4 s, 8 s… (**exponential backoff**), up to a
maximum number of tries, then drop the batch. Adding a little randomness
(**jitter**) stops many clients from retrying at the exact same moment.

While the thread is waiting to retry, new spans keep piling up in the buffer. That's
another reason the buffer needs a limit.

**What you decide:** timeout, max retries, wait times, and what happens after the last try.

---

## 8. Keeping SDK errors out of the app

Every **public** SDK function (start span, end span, flush...) wraps its body:

```python
import logging
log = logging.getLogger("tracewise")

def public_function():
    try:
        ...                       # real work
    except Exception:
        log.exception("tracewise: something failed, ignoring")
```

- Use `logging` with a named logger, not `print`. The app decides what to show.
- Catch `Exception`, not everything (`BaseException` includes Ctrl+C, which must still work).
- The background loop needs its own `try/except` inside the loop. An uncaught error
  in a thread silently kills that thread, and nothing gets sent ever again.
- Remember section 1: the **app's** exceptions inside a span pass through untouched.

**What you decide:** where the safety nets go, and what gets logged at which level.

---

## 9. Configuration

Common settings: API URL, API key, batch size, flush interval, max buffer size,
**enabled on/off** (turn tracing off in tests with no code change).

| Where settings come from | Good | Bad |
|---|---|---|
| Constructor arguments `Tracewise(api_key=...)` | explicit, easy to test | app must pass them |
| Environment variables `TRACEWISE_API_KEY` | no code change between dev/prod | hidden |
| Both (argument wins, env var as fallback) | common in real SDKs | a little more code |

Also decide: one **global** client (`tracewise.init(...)` then plain functions) or an
**object** the app creates and passes around. Global is easier to use; an object is easier
to test and allows two clients.

Missing API key: crash at startup, or log a warning and run disabled? (Think about rule #2.)

---

## 10. How real SDKs answered these (for orientation, not copying)

- **OpenTelemetry Python**: `with tracer.start_as_current_span("name"):` (context manager,
  implicit parent via `contextvars`). Its `BatchSpanProcessor` defaults: buffer 2048
  spans, send every 5 s or every 512 spans, **drops** spans when the buffer is full,
  flushes on shutdown.
- **Langfuse**: an `@observe()` decorator plus context managers; nesting is automatic;
  `flush()` must be called in short scripts or data is lost.

Same pattern everywhere: easy span API → implicit nesting → bounded buffer → background batch
sender → drop rather than hurt the app → flush at exit.

---

## 11. Common confusions

- **"Flush happens automatically."** Normal sending does. Flush is the *forced*, send-now call.
- **"Swallow all exceptions in the span."** No: swallow SDK errors, pass app errors through.
- **"Daemon thread = safe exit."** It exits, but it drops what's in the buffer. Flush first.
- **"A global variable is fine for the current span."** Not with concurrent requests: use `contextvars`.
- **"Retry everything."** Only temporary failures (429, 5xx, network). Never 401/422.

---

## 12. Cheat sheet: design doc section → what to read here

| SDK_DESIGN.md section | Read |
|---|---|
| 1. Goals and non-goals | §0, rules in sdk.md |
| 2. Developer API | §1, §2, §3 |
| 3. Data | §3, §4 |
| 4. Buffering | §5 |
| 5. Background sending | §6, §7 |
| 6. Error handling | §7, §8 |
| 7. Configuration | §9 |

---

## 13. Self-quiz

1. Why is a `with` block safer than separate start/end calls?
2. Inside a span, RepoLens raises `ValueError`. What should the span do with it?
3. Why can't "current span" be a plain global variable?
4. What does `contextvars.reset(token)` give you that a nested span needs?
5. Why does `queue.put()` (without `nowait`) break a core SDK rule?
6. A daemon thread is sending spans and the app exits. What happens to the buffer, and what fixes it?
7. Name two answers the SDK should retry and two it shouldn't.
8. Why does the background loop need its own `try/except`?

<details>
<summary>Answers</summary>

1. `__exit__` always runs, even if the code raises, so the span is always finished and can record the error.
2. Record it (status fail, reason), then let it continue to the app (`__exit__` returns False).
3. Two requests running at the same time would overwrite each other's current span.
4. It restores the previous value, so when a child ends, its parent is "current" again.
5. It waits when the buffer is full, which blocks the app.
6. The daemon thread is killed and buffered spans are lost; flush at exit (e.g. via `atexit`).
7. Retry: 429, 5xx, timeout/connection error. Don't retry: 401, 422.
8. An uncaught error kills the thread quietly, and nothing is ever sent again.

</details>
