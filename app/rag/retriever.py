from __future__ import annotations

from collections import OrderedDict

from app.config import settings
from app.rag.bm25_store import BM25Store
from app.rag.embeddings import EmbeddingProvider, get_embedding_provider
from app.rag.reranker import LocalReranker
from app.rag.schemas import SearchResult
from app.rag.vector_store import LocalVectorStore


def _normalize(results: list[SearchResult], score_field: str = "score") -> list[SearchResult]:
    if not results:
        return []
    scores = [max(0.0, float(getattr(result, score_field) or result.score)) for result in results]
    max_score = max(scores)
    min_score = min(scores)
    normalized: list[SearchResult] = []
    for result, score in zip(results, scores):
        if max_score <= 0:
            norm = 0.0
        elif max_score == min_score:
            norm = 1.0
        else:
            norm = (score - min_score) / (max_score - min_score)
        normalized.append(result.model_copy(update={"score": float(norm)}))
    return normalized


class Retriever:
    def __init__(
        self,
        vector_store: LocalVectorStore | None = None,
        bm25_store: BM25Store | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        reranker: LocalReranker | None = None,
    ):
        self.embedding_provider = embedding_provider or get_embedding_provider()
        self.vector_store = vector_store or LocalVectorStore()
        self.bm25_store = bm25_store or BM25Store()
        self.reranker = reranker or LocalReranker()
        if vector_store is None:
            self.vector_store.load()
        if bm25_store is None:
            self.bm25_store.load()

    def search(
        self,
        query: str,
        strategy: str | None = None,
        top_k: int | None = None,
    ) -> list[SearchResult]:
        selected = (strategy or settings.search_strategy).lower()
        k = top_k or settings.top_k
        if selected == "semantic":
            return _normalize(self._semantic(query, k), "vector_score")[:k]
        if selected == "bm25":
            return _normalize(self._bm25(query, k), "bm25_score")[:k]
        if selected == "hybrid":
            return self._hybrid(query, k)
        if selected == "hybrid_rerank":
            return self.reranker.rerank(query, self._hybrid(query, max(k * 2, k)), k)
        raise ValueError(f"Unknown search strategy: {selected}")

    def _semantic(self, query: str, top_k: int) -> list[SearchResult]:
        query_vector = self.embedding_provider.embed_query(query)
        return self.vector_store.search(query_vector, top_k=top_k)

    def _bm25(self, query: str, top_k: int) -> list[SearchResult]:
        return self.bm25_store.search(query, top_k=top_k)

    def _hybrid(self, query: str, top_k: int) -> list[SearchResult]:
        candidate_k = max(top_k * 4, top_k)
        vector_results = _normalize(self._semantic(query, candidate_k), "vector_score")
        bm25_results = _normalize(self._bm25(query, candidate_k), "bm25_score")
        merged: OrderedDict[str, SearchResult] = OrderedDict()

        for result in vector_results:
            merged[result.id] = result.model_copy(
                update={
                    "score": settings.vector_weight * result.score,
                    "vector_score": result.score,
                    "bm25_score": 0.0,
                }
            )
        for result in bm25_results:
            if result.id in merged:
                existing = merged[result.id]
                merged[result.id] = existing.model_copy(
                    update={
                        "score": existing.score + settings.bm25_weight * result.score,
                        "bm25_score": result.score,
                    }
                )
            else:
                merged[result.id] = result.model_copy(
                    update={
                        "score": settings.bm25_weight * result.score,
                        "vector_score": 0.0,
                        "bm25_score": result.score,
                    }
                )
        results = list(merged.values())
        results.sort(key=lambda item: item.score, reverse=True)
        return results[:top_k]
