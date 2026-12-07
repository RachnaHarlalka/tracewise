# RepoLens web

Chat UI for RepoLens: index a public GitHub repo, then ask questions about it.
Next.js (App Router) + Tailwind. Talks only to the RepoLens API (`apps/repolens`). See ADR 0005.

## Run
1. Postgres: `docker compose up -d` (repo root). Ollama running.
2. API: `cd apps/repolens && uv run uvicorn repolens.api:app --reload`
3. UI: `cd apps/repolens-web && npm install && npm run dev`, open http://localhost:3000

The API URL defaults to `http://localhost:8000`; to change it, copy `.env.example` to `.env.local`.
The API allows `http://localhost:3000` by CORS (`REPOLENS_CORS_ORIGINS` to change it).

## Layout
- `src/lib/types.ts`: request/response types, mirror `repolens/schemas.py`
- `src/lib/api.ts`: `indexRepo`, `chat`, error handling (FastAPI `detail` → message)
- `src/lib/storage.ts`: indexed repos kept in localStorage
- `src/components/`: `RepoLensApp` (state), `IndexForm`, `RepoList`, `ChatPanel`, `Message`
