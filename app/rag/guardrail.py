from __future__ import annotations

from app.config import settings
from app.rag.schemas import GuardrailDecision, SearchResult


INSUFFICIENT_CONTEXT_ANSWER = "知识库中没有足够依据回答该问题。请补充相关文档后再尝试。"


def assess_retrieval(
    results: list[SearchResult], min_score: float | None = None
) -> GuardrailDecision:
    threshold = settings.min_retrieval_score if min_score is None else min_score
    confidence = max((float(result.score) for result in results), default=0.0)
    if not results or confidence < threshold:
        return GuardrailDecision(
            allowed=False,
            answer_status="insufficient_context",
            retrieval_confidence=confidence,
            message=INSUFFICIENT_CONTEXT_ANSWER,
        )
    return GuardrailDecision(
        allowed=True,
        answer_status="answered",
        retrieval_confidence=confidence,
        message="retrieval_context_sufficient",
    )
