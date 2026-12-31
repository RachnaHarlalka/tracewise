# What an SDK is, properly

Written 2026-12-23, before designing the Tracewise Python SDK.
Goal: understand what an SDK is and what the Tracewise one must do. The design itself
(how it works) is mine to decide, in docs/architecture/SDK_DESIGN.md.

---

## 1. In one sentence

An **SDK** (software development kit) is a library a company gives to other developers, so their
code can use its service with a few function calls instead of raw HTTP requests.

Examples you've used or seen:
- **Stripe SDK**: `stripe.PaymentIntent.create(amount=500, currency="eur")` instead of building the HTTP request, auth header, retries.
- **boto3** (AWS), **the `ollama` Python package** (you used it in RepoLens: `ollama.chat(...)` hides the HTTP call to the Ollama server).

An SDK **wraps an API**: the API is the door, the SDK is the friendly handle on it.

---

## 2. The Tracewise SDK

A small Python library that RepoLens (or any AI app) imports. It:

1. **Records**: while the app runs, notes each step (a span): name, start/end time, input, output,
   tokens, success or failure.
2. **Links**: knows which step happened *inside* which (retrieval and the LLM call happen inside
   "chat"), so each span gets a `parent_span_id`. It creates all IDs itself.
3. **Ships**: collects finished spans in memory and sends them to `POST /ingest` in **batches**,
   from a **background thread**, with the app's API key.

**Analogy: a plane's flight recorder.** The pilot never stops flying to write things down; the
recorder notes everything quietly and someone else collects the notes later. If the recorder
breaks, the plane keeps flying.

---

## 3. The rules it must follow

| Rule | Why |
|---|---|
| Never slow the app down | recording must be cheap; sending happens in the background |
| Never crash the app | every SDK error is caught and logged, never raised into app code |
| Retry on 5xx and 429, never on 401 / 422 | 5xx = our side, try later; 4xx = the request is wrong, retrying won't help (HTTP deep dive) |
| Before a 202 the batch is the SDK's job | if there's no 202, it hasn't been handed over (the 202 handoff) |
| Generic | nothing RepoLens-specific; app details go in `metadata` |

---

## 4. Words you'll need for the design

- **Buffer**: a list in memory where finished spans wait to be sent.
- **Batch**: a group of spans sent in one request (e.g. every few seconds, or when there are N).
- **Background thread**: a second line of work inside the same program; the app keeps running
  while it sends. (Python: the `threading` module.)
- **Flush**: send everything in the buffer right now (e.g. when the app is shutting down).
- **Context**: "what is happening right now", e.g. which span is currently open, so a new span
  knows its parent. (Python has a `contextvars` module for this.)
- **Instrumentation**: adding the SDK calls to an app's code. *Manual* = you write them (Phase 2);
  *auto* = the SDK wraps a library like the Ollama client for you (Phase 5).

---

## 5. What the SDK sends

Exactly what `/ingest` already accepts:

```
POST /ingest
Authorization: Bearer <project API key>
{"traces": [...], "spans": [...]}
```

Each span has its own `id`, its `trace_id`, and its `parent_span_id` (or none for the top step).

---

## 6. The questions the design doc must answer

1. **Span API**: what does app code write to say "this block is a span"?
2. **Nesting**: how does a span find its parent without the app passing IDs by hand?
3. **Buffering**: when to send (time? count?), and what if the buffer fills up?
4. **Background sending**: who sends, and what happens on 5xx, 429, 401, a timeout?
5. **Shutdown**: what happens to spans still in the buffer when the app exits?
6. **Errors**: how does every SDK error stay out of the app?

---

## 7. Self-quiz

1. In your own words: what's the difference between an API and an SDK?
2. Name two things the Tracewise SDK does so the app developer doesn't have to.
3. Why must sending happen in a background thread?
4. The API answers 422. Should the SDK retry? And on 503?
5. What does "flush" mean, and when is it needed?

<details>
<summary>Answers</summary>

1. The API is the service's door (HTTP endpoints); the SDK is a library that calls that door for you.
2. Any two of: creating IDs, linking parents, timing, batching, background sending, retries, auth header.
3. So the app never waits for the network; a slow or down Tracewise must not slow the app.
4. 422: no, the data is wrong and will stay wrong. 503: yes, later.
5. Send everything in the buffer now; needed when the app is about to exit, or spans would be lost.

</details>
