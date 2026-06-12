from __future__ import annotations

import time

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.auth.service import require_user
from app.graphrag.graph_store import Neo4jGraphStore
from app.graphrag.pipeline import GraphRAGPipeline
from app.graphrag.search import GraphRAGSearcher


router = APIRouter(prefix="/graph", tags=["graphrag"])


class GraphBuildRequest(BaseModel):
    clear: bool = False
    chunks_path: str | None = None


class GraphSearchRequest(BaseModel):
    query: str
    search_type: str = "auto"
    top_k: int = 5


@router.get("/health")
def graph_health() -> dict:
    return Neo4jGraphStore().health_check()


@router.post("/build")
def graph_build(request: Request, payload: GraphBuildRequest | None = None) -> dict:
    require_user(request)
    payload = payload or GraphBuildRequest()
    return GraphRAGPipeline().build(chunks_path=payload.chunks_path, clear=payload.clear)


@router.post("/search")
def graph_search(payload: GraphSearchRequest) -> dict:
    started = time.perf_counter()
    result = GraphRAGSearcher().search(
        payload.query,
        search_type=payload.search_type,
        top_k=payload.top_k,
    )
    return {
        **result.model_dump(),
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }
