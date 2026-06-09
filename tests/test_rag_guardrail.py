from app.rag.guardrail import assess_retrieval
from app.rag.schemas import SearchResult


def test_guardrail_rejects_low_score():
    result = SearchResult(
        id="c1",
        text="irrelevant",
        source="x.md",
        file_name="x.md",
        file_type="md",
        score=0.05,
    )

    decision = assess_retrieval([result], min_score=0.18)

    assert decision.allowed is False
    assert decision.answer_status == "insufficient_context"
    assert "没有足够依据" in decision.message
