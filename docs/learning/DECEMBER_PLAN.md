# December 2026 plan

Deadline: **31 Dec**. Carries over everything left from November (see NOVEMBER_PLAN.md),
then the SDK. Dates are sized on Step 7's real pace (~1.5 weeks per big step), not on hope.
Last week of December is buffer for holidays and slippage.

## Committed
- [ ] Close Phase 1: Step 7 log entry, Phase 1 review, "explain RAG to a friend", PRs merged (from Nov)
- [ ] Build the backend that records every AI request step by step: ingestion API, queue and background worker (from Nov)
- [ ] Python SDK: record spans by hand, send them in background batches, never crash the app
- [ ] Instrument RepoLens with the SDK so real traces land in Postgres

## Checkpoints
| By | Done means |
|---|---|
| Wed 2 Dec | Step 7 log entry, Phase 1 review + "explain RAG to a friend", step6/step7 PRs merged to `main` |
| Fri 4 Dec | Phase 2 Learn + Try: one RepoLens question drawn as a span tree on paper |
| Wed 9 Dec | Traces/spans tables (I design them) + ingestion API returning 202 |
| Mon 14 Dec | Redis queue + worker writes queued spans to Postgres (last November item) |
| Mon 21 Dec | Python SDK: manual spans, background batching, errors swallowed |
| Wed 23 Dec | RepoLens instrumented, real traces in Postgres. Phase 2 done |
| 24–31 Dec | Buffer, then Phase 2 review + log |

## If behind (cut in this order)
1. Instrumenting RepoLens (moves to January)
2. SDK batching (send synchronously first, batch later)
Never cut: ingestion API, queue, worker.

## Not in December
Dashboard (Phase 3), evals (Phase 4). January.

## Rules
- I write the Tracewise code myself. Unisnap is AI-built, time-boxed.
- Check this file at the start of each week; tick boxes and move dates honestly.
