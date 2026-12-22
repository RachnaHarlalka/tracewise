import redis
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from tracewise_api.auth import get_project_id
from tracewise_api.schemas import SpanIn, TraceIn
from tracewise_api.services.queue import push_batch

router = APIRouter()

@router.post("/ingest", status_code=202,)
def ingest(project_id: Annotated[int,Depends(get_project_id)], traces:list[dict[str,Any]] = [], spans: list[dict[str,Any]] = [] ):

  valid_traces, rejected_traces = [], []

  for item in traces:
    try:
      valid_traces.append(TraceIn.model_validate(item).model_dump(mode="json"))
    except ValidationError:
      rejected_traces.append(item.get("id"))

  valid_spans, rejected_spans = [], []

  for item in spans:
    try:
      valid_spans.append(SpanIn.model_validate(item).model_dump(mode="json"))
    except ValidationError:
      rejected_spans.append(item.get("id"))

  if valid_traces or valid_spans:
    msg = {
      "project_id":project_id,
      "traces":valid_traces,
      "spans":valid_spans,
      "received_at":datetime.now(timezone.utc).isoformat()
    }

    try:
      push_batch(msg)
    except redis.exceptions.ConnectionError:
      raise HTTPException(status_code=503, detail="Queue unavailable, retry later")

  # 4. Tell the SDK what happened.
  return {
      "accepted_traces": len(valid_traces),
      "accepted_spans": len(valid_spans),
      "rejected_trace_ids": rejected_traces,
      "rejected_span_ids": rejected_spans,
  }










