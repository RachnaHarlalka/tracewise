import json
import os

import redis

INGEST_QUEUE = "tracewise:ingest"

r = redis.Redis.from_url(os.getenv("REDIS_URL","redis://localhost:6379/0"), decode_responses=True)

def push_batch(message: dict) -> None:
  json_str = json.dumps(message)
  r.lpush(INGEST_QUEUE, json_str)
