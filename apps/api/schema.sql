-- Tracewise storage: one project (an app that sends data) has many traces; a trace has many spans.
-- Generic for any AI app: app-specific details go in the `metadata` JSONB columns.
-- Runs once, when the Tracewise Postgres volume is created (docker-entrypoint-initdb.d).
-- After changing it, apply the same change to the live DB with ALTER TABLE (keeps data), or
-- recreate only the Tracewise DB (wipes its data):
--   docker compose rm -sf tracewise-db && docker volume rm tracewise_tracewise_data && docker compose up -d tracewise-db
-- Never `docker compose down -v`: it also deletes RepoLens's database volume.
--
-- IDs of traces and spans are UUIDs created by the SDK, so a child can point to its parent
-- before anything is saved. spans.trace_id and spans.parent_span_id have no foreign keys on
-- purpose: a span is sent when it ends, so children usually arrive before their parent span
-- and before their trace.

CREATE TABLE projects(
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  api_key_hash TEXT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);


CREATE TABLE traces(
  id UUID PRIMARY KEY,
  name TEXT,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  start_time TIMESTAMPTZ NOT NULL,
  end_time TIMESTAMPTZ,
  status TEXT NOT NULL
        CHECK (status in ('success', 'fail')),
  failed_reason TEXT,
  input JSONB,
  output JSONB,
  session_id TEXT,
  metadata JSONB

);

CREATE TABLE spans(
  id UUID PRIMARY KEY,
  name TEXT NOT NULL,
  parent_span_id UUID,
  project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  trace_id UUID NOT NULL,
  model TEXT,
  status TEXT NOT NULL
          CHECK (status in ('success', 'fail')),
  failed_reason TEXT,
  prompt_tokens INTEGER,
  output_tokens INTEGER,
  start_time TIMESTAMPTZ NOT NULL,
  end_time TIMESTAMPTZ,
  input JSONB,
  output JSONB,
  metadata JSONB
);

CREATE INDEX trace_id_index on spans(trace_id);
