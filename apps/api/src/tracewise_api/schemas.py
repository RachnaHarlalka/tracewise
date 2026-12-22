from uuid import UUID
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Any, Literal
import json

class TraceIn(BaseModel):
  id : UUID
  name : str | None = None
  status : Literal["fail", "success"]
  start_time : datetime
  end_time : datetime
  failed_reason : str | None = None
  input : Any | None = None
  output : Any | None = None
  session_id : str | None = None
  metadata : dict[str,Any] | None = None


class SpanIn(BaseModel):
  id : UUID
  name : str
  parent_span_id : UUID | None = None
  trace_id : UUID
  model : str | None = None
  status : Literal["fail", "success"]
  failed_reason : str | None = None
  prompt_tokens : int | None = Field(default=None, ge=0)
  output_tokens : int | None = Field(default=None, ge=0)
  start_time : datetime
  end_time : datetime
  input : Any | None = None
  output : Any | None = None
  metadata : dict[str,Any] | None = None

class IngestRequest(BaseModel):
  traces : list[TraceIn]
  spans : list[SpanIn]
