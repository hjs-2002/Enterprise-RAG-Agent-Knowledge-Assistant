from __future__ import annotations

from app.rag.bm25_store import bm25_tokenize
from app.rag.schemas import SearchResult


class LocalReranker:
    def rerank(self, query: str, results: list[SearchResult], top_k: int) -> list[SearchResult]:
        query_terms = set(bm25_tokenize(query))
        if not query_terms:
            return results[:top_k]
        reranked: list[SearchResult] = []
        for result in results:
            doc_terms = set(bm25_tokenize(result.text))
            overlap = len(query_terms & doc_terms) / max(1, len(query_terms))
            phrase_bonus = 0.08 if query.strip() and query.strip() in result.text else 0.0
            base_score = max(0.0, float(result.score))
            new_score = min(1.0, 0.72 * base_score + 0.28 * overlap + phrase_bonus)
            reranked.append(result.model_copy(update={"score": new_score}))
        reranked.sort(key=lambda item: item.score, reverse=True)
        return reranked[:top_k]


class CrossEncoderReranker:
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        try:
            from sentence_transformers import CrossEncoder

            self.model = CrossEncoder(model_name)
            self.fallback: LocalReranker | None = None
        except Exception:
            self.model = None
            self.fallback = LocalReranker()

    def rerank(self, query: str, results: list[SearchResult], top_k: int) -> list[SearchResult]:
        if self.model is None:
            return self.fallback.rerank(query, results, top_k) if self.fallback else results[:top_k]
        pairs = [(query, result.text) for result in results]
        scores = self.model.predict(pairs)
        updated = [
            result.model_copy(update={"score": float(score)})
            for result, score in zip(results, scores)
        ]
        updated.sort(key=lambda item: item.score, reverse=True)
        return updated[:top_k]
