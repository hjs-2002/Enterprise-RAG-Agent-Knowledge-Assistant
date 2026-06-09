from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import settings
from app.rag.pipeline import build_index


router = APIRouter(tags=["ingest"])


class IngestRequest(BaseModel):
    directory: str | None = None
    clear: bool = True


@router.post("/ingest")
def ingest(payload: IngestRequest | None = None) -> dict:
    payload = payload or IngestRequest()
    directory = Path(payload.directory) if payload.directory else settings.raw_dir
    result = build_index(directory, clear=payload.clear)
    return {"ok": True, **result}
