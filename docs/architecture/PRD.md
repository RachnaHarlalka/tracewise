# Tracewise — Product Requirements Document

- Status: draft v0.1
- Owner: Rachna Harlalka
- Last updated: 2026-12-01
- Related: [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md), [ROADMAP.md](../learning/ROADMAP.md), [decisions/](../decisions/)

Items marked **[DECIDE]** are open product decisions for the owner. Numbers
marked *(proposed)* are starting targets to confirm or change.

---

## 1. Problem

AI apps fail quietly. The LLM almost always returns *something*, but it can be
wrong, made up, slow or expensive, and nothing crashes. Developers of AI apps
cannot answer two basic questions:

1. **What happened?** When a user gets a bad answer, what did the app retrieve,
   what prompt did it send, what did the model reply, and how long and how many
   tokens did each step take?
2. **Did my change make it better?** When a prompt, model or setting changes,
   is quality up or down, measured, before shipping?

## 2. Product summary

Tracewise is a self-hosted LLM observability and evaluation platform in the
same space as Langfuse and LangSmith. It has two halves:

- **Observe:** an SDK records each request as a trace of nested spans and
  sends it to Tracewise in the background. A dashboard shows traces, span
  trees, latency, tokens and cost.
- **Evaluate:** datasets, prompt versions and eval runs, scored by code
  graders, an LLM judge and human labels. Runs are compared side by side, and
  a CI gate blocks changes that lower quality.

It supports this loop: observe real usage → spot a problem → turn bad traces
into test cases → change the prompt or code → evaluate new vs old → ship only
if better.

## 3. Goals

- **G1.** Any AI app can send traces to Tracewise through an SDK, without
  Tracewise knowing anything about that app.
- **G2.** Tracing never slows down or crashes the traced app.
- **G3.** A developer can open any trace and see every step, with inputs,
  outputs, timing, tokens and cost.
- **G4.** A developer can measure the quality of a prompt or model version
  against a dataset, and compare two versions item by item.
- **G5.** The LLM judge's trustworthiness is measured against human labels,
  not assumed.
- **G6.** Quality regressions are caught automatically in CI.
- **G7.** Everything runs locally for free (Docker Compose, Ollama).

## 4. Non-goals

- Not a hosted or multi-tenant SaaS. No billing, no organisations.
- **[DECIDE]** Authentication: none, or a single API key for ingestion?
- No automatic fixing of apps. Tracewise gives evidence; the developer decides.
- No paid model APIs or cloud services (see ADR 0002).
- No model training or fine-tuning.
- No SDKs other than Python in v1 (other languages may send traces over HTTP).
- Not a general logging or APM tool. Scope is AI request steps.

## 5. Users

| User | Need |
|---|---|
| **AI app developer** (primary) | Debug bad answers; prove changes improve quality before shipping |
| **Reviewer in CI** | A clear pass/fail on quality for each PR |
| **Human labeller** (often the same developer) | Quickly label outputs good/bad to calibrate the judge |

First real customer: **RepoLens**, a "chat with any GitHub repo" assistant
(ADR 0001). It uses Tracewise only through the SDK, like any external app.

## 6. Key user stories

1. As a developer, I wrap steps of my app with the SDK and see traces appear
   in the dashboard within seconds.
2. As a developer, I open a bad answer's trace and see which chunks were
   retrieved, the exact prompt, the completion and per-step timing.
3. As a developer, I see p50/p95 latency, token usage and cost over time.
4. As a developer, I turn a bad trace into a dataset item with an expected
   output.
5. As a developer, I save prompt v2, run it against a dataset, and compare it
   with v1: which items improved, which regressed, average scores.
6. As a developer, I label a sample of outputs and see how often the LLM judge
   agrees with me.
7. As a reviewer, my PR fails if eval scores drop below a threshold.

## 7. Functional requirements

### 7.1 Tracing model
- **FR-1.** A trace is one request through an app. A span is one step in it.
  Spans can nest to any depth, forming a tree.
- **FR-2.** A generation is a span that is an LLM call. It also records model,
  prompt, completion, input/output tokens and cost.
- **FR-3.** Every trace and span accepts free-form `metadata`. App-specific
  fields go there and nowhere else.
- **FR-4.** Spans record start time, end time, status (ok/error) and error
  message.
- The exact data model is designed in Phase 2.

### 7.2 Python SDK
- **FR-5.** Create traces and spans manually (context manager or decorator).
- **FR-6.** Buffer spans in memory and send them in background batches.
- **FR-7.** Never raise into the app. Network or server errors are swallowed
  and logged. A full buffer drops data rather than blocking.
- **FR-8.** Flush on app shutdown.
- **FR-9 (Phase 5).** Auto-instrument the `ollama` client so LLM calls become
  generations without manual code.

### 7.3 Ingestion
- **FR-10.** An HTTP API accepts batches of spans and returns `202 Accepted`
  as soon as they are queued, before they reach the database.
- **FR-11.** A Redis queue sits between the API and the database. A worker
  writes queued spans to Postgres.
- **FR-12.** Re-sending the same span does not create a duplicate.
- **FR-13.** Spans may arrive out of order or before their parent.
- **FR-14.** Invalid payloads are rejected with a clear 4xx error.

### 7.4 Dashboard
- **FR-15.** Traces list with filters (time range, status, name, metadata).
- **FR-16.** Trace detail as a span tree with timing bars, inputs and outputs.
- **FR-17.** Stats: trace count, p50/p95 latency, tokens and cost over time.

### 7.5 Evaluation
- **FR-18.** Datasets of input items, optionally with expected outputs,
  created by hand or from existing traces.
- **FR-19.** Prompt versions: saved, numbered, immutable templates.
- **FR-20.** Eval run = dataset + prompt version + model. Runs as a background
  job, runs every item, grades every output and stores results linked to
  the traces it produced.
- **FR-21.** Graders: code checks (deterministic), LLM judge (rubric-based),
  human labels.
- **FR-22.** Comparison view of two runs: per-item improved/regressed/same,
  and averages per grader.

### 7.6 Trust and automation (Phase 5)
- **FR-23.** Labelling UI to mark outputs good/bad with an optional note.
- **FR-24.** Judge agreement: agreement rate and Cohen's kappa between judge
  and human labels.
- **FR-25.** GitHub Action runs an eval on each PR and fails it when scores
  fall below a threshold or regress against `main`.

### 7.7 Optional (Phase 6)
- ClickHouse store for analytics queries, OpenTelemetry (OTLP) ingestion,
  load test, demo video.

## 8. Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NFR-1 | SDK overhead per span on the app's request path | < 1 ms *(proposed)* |
| NFR-2 | Ingestion API response time | p95 < 50 ms *(proposed)* |
| NFR-3 | Time from span sent to visible in dashboard | < 5 s *(proposed)* |
| NFR-4 | App keeps working when Tracewise is down | 100% (no errors, no slowdown) |
| NFR-5 | Dashboard trace list with 10k traces | loads < 2 s *(proposed)* |
| NFR-6 | Setup from fresh clone | one `docker compose up` + documented steps |
| NFR-7 | Cost | $0: free, local, no paid APIs |
| NFR-8 | Genericity | a second app is traced with zero Tracewise code changes |

## 9. Success metrics

- **Portfolio proof:** Tracewise finds a real RepoLens problem, a fix is made,
  and an eval shows a measured before/after improvement.
- **Genericity proof:** a second, unrelated tiny app is traced with zero
  Tracewise changes.
- **Judge trust:** judge agreement with human labels is reported;
  **[DECIDE]** the kappa threshold above which the judge is trusted for the CI gate.
- **CI proof:** a deliberately worse prompt fails the CI gate.

## 10. Milestones and acceptance criteria

Full step detail: [ROADMAP.md](../learning/ROADMAP.md). Dates: monthly plans in
`docs/learning/`.

| Phase | Done when |
|---|---|
| 1. RepoLens | `POST /indexes` and `POST /chat` work against Postgres + pgvector; answers cite file paths |
| 2. Span recording | A RepoLens question produces a full trace in Postgres via SDK → API → queue → worker; stopping the API does not break RepoLens |
| 3. Dashboard | Any trace opens as a correct span tree; p50/p95 latency and cost are shown |
| 4. Evals | Two prompt versions run against one dataset and the comparison shows per-item improved/regressed |
| 5. Trust + automation | Judge kappa vs human labels is shown; a PR with a worse prompt fails CI; Ollama calls are traced without manual spans |
| 6. Optional | Chosen extras are shipped and documented |

## 11. Architecture (summary)

```
Observe:  App + SDK → Ingestion API (202) → Redis queue → Worker → Postgres ← Dashboard
Evaluate: Dataset + prompt version → Eval runner (job) → Graders → Postgres → Comparison + CI gate
```

Stack: Python SDK, FastAPI, Redis, Postgres, Next.js + Tailwind, Docker
Compose, GitHub Actions, Ollama. Details and reasons: PROJECT_OVERVIEW.md and
ADRs 0002–0004.

## 12. Risks and open questions

| Risk / question | Mitigation or decision needed |
|---|---|
| Small local judge (llama3.2:3b) is unreliable | Measure agreement with human labels (FR-24); never trust it blindly |
| Judge returns malformed output | Strict structured output, validate, retry, record failures |
| Ollama is slow on a laptop, eval runs take long | Small datasets first; run evals as background jobs |
| Sensitive data in prompts stored in traces | **[DECIDE]** masking hook in SDK, or out of scope for v1 |
| Unbounded trace storage | **[DECIDE]** retention policy (e.g. delete after N days) |
| CI gate thresholds are arbitrary at first | Start loose, tighten after real runs |
| Cost tracking for free local models | **[DECIDE]** show token counts only, or a configurable price per model |
| Should live traces be scored automatically (online eval)? | Not in v1; candidate for after Phase 5 |

## 13. Future (after v1)

- Online evaluation: score a sample of live traces automatically.
- Drift alerts on quality and latency over time.
- Session view: group traces by conversation.
- TypeScript SDK.
- Multiple judges side by side.
