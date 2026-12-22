from fastapi import FastAPI
from tracewise_api.routers import ingest


app = FastAPI()

app.include_router(ingest.router)

@app.get("/health")
def health():
  return {'status':'ok'}

