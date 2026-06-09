from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile

from app.config import settings
from app.rag.document_loader import SUPPORTED_SUFFIXES
from app.rag.pipeline import build_index


router = APIRouter(tags=["upload"])


@router.post("/upload")
async def upload(
    files: list[UploadFile] = File(...),
    build_after_upload: bool = Form(False),
) -> dict:
    saved: list[str] = []
    for file in files:
        filename = Path(file.filename or "uploaded.txt").name
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            return {"ok": False, "error": f"Unsupported file type: {suffix}", "saved": saved}
        target = settings.raw_dir / filename
        counter = 1
        while target.exists():
            target = settings.raw_dir / f"{Path(filename).stem}_{counter}{suffix}"
            counter += 1
        content = await file.read()
        target.write_bytes(content)
        saved.append(str(target))
    response = {"ok": True, "saved": saved}
    if build_after_upload:
        response["index"] = build_index(settings.raw_dir, clear=True)
    return response
