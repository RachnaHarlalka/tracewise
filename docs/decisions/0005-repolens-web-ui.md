# 0005 — RepoLens web UI in Next.js

- Date: 2026-12-07
- Status: accepted

## Context
RepoLens had a working API (`POST /index`, `POST /chat`) but no proper UI, only the
October demo (`apps/repolens/demo/`), which runs the old in-memory pipeline. RepoLens
should be a usable, showcase-worthy app before Tracewise starts tracing it.

## Options considered
1. One static HTML file served by FastAPI: fastest, no build step.
2. Next.js + Tailwind app in its own folder.

## Decision
Next.js (App Router) + Tailwind in `apps/repolens-web/`. The UI code is AI-generated
(it is not core learning code). The browser calls the FastAPI server directly;
FastAPI allows the UI origin with CORS (`REPOLENS_CORS_ORIGINS`).

## Why
- Built properly from the start instead of rewriting a throwaway page later.
- Same stack as the Tracewise dashboard (Phase 3), so the setup is learned once.
- Separate folder: `apps/web` stays reserved for the Tracewise dashboard, and RepoLens
  stays a normal "customer app" with its own frontend.
- Direct calls with CORS, not a Next.js rewrite proxy: indexing can take minutes and a
  proxy has a request timeout.

Trade-offs: a second toolchain (Node) for RepoLens; the indexed-repo list lives in the
browser's localStorage because the API has no "list indexes" endpoint yet.
