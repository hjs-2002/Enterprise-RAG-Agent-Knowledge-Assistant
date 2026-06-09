from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.evaluation.compare import render_markdown_report
from app.evaluation.runner import compare_strategies, evaluate_strategy


router = APIRouter(tags=["evaluate"])


class EvaluateRequest(BaseModel):
    strategy: str = "hybrid_rerank"


class CompareRequest(BaseModel):
    strategies: list[str] | None = None


@router.post("/evaluate")
def evaluate(payload: EvaluateRequest | None = None) -> dict:
    payload = payload or EvaluateRequest()
    return evaluate_strategy(payload.strategy)


@router.post("/evaluate/compare")
def compare(payload: CompareRequest | None = None) -> dict:
    return compare_strategies(payload.strategies if payload else None)


@router.post("/evaluate/report")
def report() -> dict:
    return {"markdown": render_markdown_report()}
