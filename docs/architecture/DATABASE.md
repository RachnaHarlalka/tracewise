# Tracewise database

Source of truth: [apps/api/schema.sql](../../apps/api/schema.sql). Runs in the `tracewise-db` service (port 5434).

## Hierarchy
project (an app that sends data) → traces (one request each) → spans (the steps inside a request, nested by `parent_span_id`).

## ER diagram
![Tracewise ER diagram](tracewise-er.svg)

Generated from the schema: `python3 scripts/er_diagram.py` (repo root). Never edit the SVG by hand.
Solid line = enforced foreign key. Dashed line = stored link without a foreign key
(spans are sent when they end, so children usually arrive before their parent and their trace).

## Example: one RepoLens question
```
projects   id=1  RepoLens
└── traces   id=T9  "chat"  project_id=1
    └── spans  (all trace_id=T9)
        chat            parent=null   ← root
        ├── retrieve        parent=chat
        │   ├── embed_question  parent=retrieve
        │   └── search_chunks   parent=retrieve
        └── tool_loop       parent=chat
            ├── llm_call 1      parent=tool_loop
            ├── list_issues     parent=tool_loop
            └── llm_call 2      parent=tool_loop
```

## Parked (add when needed)
- `spans.span_type` (llm, tool, retrieval, default)
- index for "latest traces of a project": `traces(project_id, start_time DESC)`
