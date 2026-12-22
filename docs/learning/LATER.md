# Later: efficiency and hardening

Deferred on purpose. December rule: build features in their most basic working form first;
this list is worked through after the December plan is done. Add items here instead of fixing
them mid-feature.

## Ingestion API (apps/api)
- [ ] Postgres down → API key check returns 500. Reply 503, and cache key hash → project ID (refresh every minute or so).
- [ ] Redis has no saving to disk: add `--appendonly yes` and a named volume for `/data` (Redis deep dive, section 6).
- [ ] Only `redis.ConnectionError` becomes 503; catch `redis.RedisError` (timeouts too).
- [ ] No limit on batch size: reject very large batches with 413.
- [ ] `end_time` is required in Pydantic but nullable in SQL; decide, and check `end_time >= start_time`.
- [ ] `prompt_tokens` / `output_tokens` have no upper limit; values over 2,147,483,647 can't be stored (the worker dead-letters them; reject them in the API instead).
- [ ] Clean-up: unused `IngestRequest` and `import json` in schemas.py, `import os` mid-file in auth.py, uv template leftovers, mixed indentation (`uvx ruff format`).

## Worker (apps/worker)
- [ ] Crashes if Postgres is down at start, or if Redis goes down while running.
- [ ] A crash between pop and save loses that one message: use `BLMOVE` to a processing list (Redis deep dive, section 5).
- [ ] Fixed 5 s wait: switch to growing waits (1, 2, 4… max 30 s).
- [ ] Retry has no limit, and any `OperationalError` counts as "Postgres down": a message that always fails this way blocks the queue. Count retries per message, or retry only when the connection is actually broken (`conn.broken`).
- [ ] Worker imports the whole API package just for `DB_URL` and the Redis client: move shared settings into a small shared module, or read the env vars directly.
- [ ] Clean stop on Ctrl+C.

## Database
- [ ] Index `spans(project_id)` (and `traces(project_id, start_time DESC)`): deleting a project and per-project dashboard queries scan the whole table without it.
- [ ] Schema changes are applied by hand (`ALTER TABLE`): add a simple migrations folder or tool before anyone else runs the project.

## RepoLens
- [ ] Split `api.py` into routers / services / errors.
- [ ] Chunking v2 (MRR 0.83 vs 0.42), postponed since November.
