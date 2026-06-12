from __future__ import annotations

from collections import OrderedDict

from app.config import settings
from app.rag.bm25_store import BM25Store
from app.rag.embeddings import EmbeddingProvider, get_embedding_provider
from app.rag.reranker import LocalReranker
from app.rag.schemas import SearchResult
from app.rag.vector_store import VectorStore, get_vector_store

GRAPH_STRATEGIES = {"graph_local", "graph_global", "graphrag", "hybrid_graph", "hybrid_graph_rerank"}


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
        vector_store: VectorStore | None = None,
        bm25_store: BM25Store | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        reranker: LocalReranker | None = None,
    ):
        self.embedding_provider = embedding_provider or get_embedding_provider()
        self.vector_store = vector_store or get_vector_store()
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
        if selected == "graph_local":
            return self._graph(query, "local", k)
        if selected == "graph_global":
            return self._graph(query, "global", k)
        if selected == "graphrag":
            return self._graph(query, "auto", k)
        if selected == "hybrid_graph":
            graph_results = self._graph(query, "auto", k * 2)
            if not graph_results:
                return self._hybrid(query, k)
            return self._hybrid_graph(query, k, graph_results)
        if selected == "hybrid_graph_rerank":
            graph_results = self._graph(query, "auto", k * 2)
            if not graph_results:
                return self.reranker.rerank(query, self._hybrid(query, max(k * 2, k)), k)
            reranked = self.reranker.rerank(query, self._hybrid_graph(query, max(k * 2, k), graph_results), k)
            return self._ensure_graph_result(reranked, graph_results, k)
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
                    "metadata": {**result.metadata, "source_type": result.metadata.get("source_type", "vector")},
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
                        "metadata": {**result.metadata, "source_type": "bm25"},
                    }
                )
        results = list(merged.values())
        results.sort(key=lambda item: item.score, reverse=True)
        return results[:top_k]

    def _graph(self, query: str, search_type: str, top_k: int) -> list[SearchResult]:
        if not settings.enable_graphrag:
            return []
        try:
            from app.graphrag.search import GraphRAGSearcher

            return GraphRAGSearcher().to_search_results(query, search_type=search_type, top_k=top_k)
        except Exception:
            return []

    def _hybrid_graph(self, query: str, top_k: int, graph_results: list[SearchResult]) -> list[SearchResult]:
        candidate_k = max(top_k * 4, top_k)
        vector_results = _normalize(self._semantic(query, candidate_k), "vector_score")
        bm25_results = _normalize(self._bm25(query, candidate_k), "bm25_score")
        graph_results = _normalize(graph_results, "score")
        return self._rrf_merge(
            [
                (vector_results, settings.graph_rrf_weight_vector),
                (bm25_results, settings.graph_rrf_weight_bm25),
                (graph_results, settings.graph_rrf_weight_graph),
            ],
            top_k,
        )

    def _rrf_merge(self, ranked_lists: list[tuple[list[SearchResult], float]], top_k: int) -> list[SearchResult]:
        k = 60
        merged: OrderedDict[str, SearchResult] = OrderedDict()
        scores: dict[str, float] = {}
        for results, weight in ranked_lists:
            for rank, result in enumerate(results, start=1):
                if result.id not in merged:
                    merged[result.id] = result
                    scores[result.id] = 0.0
                scores[result.id] += weight / (rank + k)
        output = [
            result.model_copy(update={"score": min(1.0, scores[result.id] * 20)})
            for result in merged.values()
        ]
        output.sort(key=lambda item: item.score, reverse=True)
        return output[:top_k]

    def _ensure_graph_result(
        self,
        results: list[SearchResult],
        graph_results: list[SearchResult],
        top_k: int,
    ) -> list[SearchResult]:
        if not graph_results or any(item.metadata.get("source_type") == "graph" for item in results):
            return results[:top_k]
        graph_best = graph_results[0]
        if len(results) < top_k:
            return [*results, graph_best]
        return [*results[: max(0, top_k - 1)], graph_best]
