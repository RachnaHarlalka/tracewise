import hashlib
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import psycopg


security = HTTPBearer()

import os
DB_URL = os.getenv("TRACEWISE_DB_URL", "postgresql://tracewise_user:postgres@localhost:5434/tracewise_db")


def get_project_id(
        credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)]
    )-> int:
  key = credentials.credentials
  key_hash = hashlib.sha256(key.encode()).hexdigest()

  with psycopg.connect(DB_URL) as conn:
      row = conn.execute("SELECT id from projects WHERE api_key_hash = %s", (key_hash,)).fetchone()
  if row is None:
      raise HTTPException(status_code=401, detail="Invalid API key")
  return row[0]
