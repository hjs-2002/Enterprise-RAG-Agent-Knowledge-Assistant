from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.llm.client import OpenAICompatibleLLM
from app.rag.vector_store import LocalVectorStore


router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    store = LocalVectorStore()
    store.load()
    return {
        "ok": True,
        "app": settings.app_name,
        "vector_backend": settings.vector_backend,
        "chunks": len(store.chunks),
        "remote_llm_disabled": settings.disable_remote_llm,
    }


@router.get("/llm/test")
def llm_test() -> dict:
    return OpenAICompatibleLLM().test()
