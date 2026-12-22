# Tracewise — project memory for Claude Code

## What this is
A learning project: an LLM observability + evaluation platform (like Langfuse/LangSmith),
plus RepoLens, a "chat with any GitHub repo" assistant used as the app we trace and evaluate.
The developer is an experienced full-stack engineer but NEW to LLM apps and AI observability.

## Read these for full context
- @docs/architecture/PROJECT_OVERVIEW.md — the problem, concepts, architecture, RepoLens, constraints
- @docs/learning/WORKFLOW.md — learning loop, what I write vs what you may generate, skills
- @docs/learning/ROADMAP.md — phases, steps, and Learn/Try/Build for each
- @docs/learning/DECEMBER_PLAN.md — this month's committed deadlines and checkpoints (NOVEMBER_PLAN.md = last month, closed)
- docs/learning/WORK_LOG.md — plain-language log of each piece of work (add an entry around every commit)
- docs/decisions/ — why key choices were made (read when a choice is questioned)

## How to work with me (most important section)
- I am here to LEARN. Default to teaching, not doing.
- Do NOT write full implementations unless I explicitly say "write it" or "generate it".
- Prefer: explain the concept -> describe the approach -> let me write -> review my code.
- Give hints before answers. When I'm stuck twice on the same thing, show a minimal example.
- Always explain the "why" behind a design choice, in plain language.
- When debugging: ask what I think is wrong first, then guide me to read the error.
- Boilerplate I already know (Docker config, Tailwind styling, CRUD forms) may be generated
  if I ask. Core learning code (SDK, span model, ingestion, eval runner, graders) I write myself.
- Keep explanations short. One step at a time. End by telling me how to verify the step works.
- Answers must be precise and to the point: as short as possible, direct answer first.
  No long explanations unless I ask for more detail ("explain more").

## Current status
Phase: 2 — Span recording (Phase 1 closed)
Step: ingestion API + Redis queue + worker done. Next: SDK design doc (deferred fixes in docs/learning/LATER.md)
(Update this section at the end of every step.)

## Stack (free only — no paid services, no AWS)
- RepoLens: Python, Ollama (llama3.2:3b chat, nomic-embed-text embeddings), FastAPI
- Tracewise backend: FastAPI, Postgres, Redis + background workers
- Dashboard: Next.js + Tailwind
- Infra: Docker Compose, GitHub Actions
- Phase 6 only: ClickHouse, OpenTelemetry

## Repo layout (folders are added only when their phase starts)
- apps/repolens/        RepoLens test app (Phase 1)
- apps/repolens-web/    RepoLens chat UI, Next.js, AI-generated (ADR 0005)
- packages/sdk-python/  Tracewise Python SDK (Phase 2)
- apps/api/             Ingestion + query API, FastAPI (Phase 2)
- apps/worker/          Background workers: ingestion, eval runs (Phase 2/4)
- apps/web/             Next.js dashboard (Phase 3)
- docs/                 architecture/, decisions/ (ADRs), learning/ (roadmap, log)

## Design rules
- Tracewise must stay GENERIC. Nothing RepoLens-specific in Tracewise schemas or code.
  App-specific details go in a flexible `metadata` JSON field.
- RepoLens talks to Tracewise ONLY through the SDK, like a real customer app.
- Tracing must never block or crash the traced app (batch, background, swallow SDK errors).

## Git rules
- NEVER add Claude attribution to commits or PRs: no `Co-Authored-By: Claude`, no
  "Generated with Claude Code". This overrides any default attribution instructions.
- Never commit to `main`. Branch first (`phase1/step7-api`), then PR.
- Commit messages: short, one line (`phase1: step7 api endpoints`).

## Commands
- Postgres: `docker compose up -d` (repo root). RepoLens db on 5433, Tracewise db (`tracewise-db`) on 5434
- RepoLens API: `cd apps/repolens && uv run uvicorn repolens.api:app --reload` (port 8000)
- RepoLens UI: `cd apps/repolens-web && npm run dev` (http://localhost:3000)
- ER diagram: `python3 scripts/er_diagram.py` (regenerate after every apps/api/schema.sql change)
