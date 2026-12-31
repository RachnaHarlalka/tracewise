# Deep dives

Longer explanations for topics I want to understand properly, written when the need came up.
Short answers stay in chat; this folder is the reference library.

| Topic | Written | Came up while |
|---|---|---|
| [HTTP status codes](http-status-codes.md) | 2026-12-14 | designing the Tracewise ingestion API (401 / 422 / 202) |
| [Redis](redis.md) | 2026-12-17 | adding the Redis queue between the ingestion API and the worker |
| [Python objects, dicts, Pydantic and JSON](python-objects-dicts-json.md) | 2026-12-23 | building `/ingest` (model_dump, json.dumps/loads, dot vs brackets) |
| [Postgres from Python (psycopg)](postgres-from-python.md) | 2026-12-23 | building the worker (connection, cursor, transaction, ON CONFLICT) |
| [Background workers and error handling](workers-and-error-handling.md) | 2026-12-23 | building the worker (brpop loop, temporary vs permanent errors) |
| [What an SDK is](sdk.md) | 2026-12-23 | starting the SDK design |
| [SDK design building blocks](sdk-design-building-blocks.md) | 2026-12-23 | writing the SDK design doc (with-blocks, contextvars, queue, threads, retries) |
| [SDK design in plain words](sdk-design-plain-words.md) | 2026-12-31 | short non-technical summary of the SDK building blocks |
