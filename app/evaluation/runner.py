from __future__ import annotations

import time

from app.config import settings
from app.evaluation.dataset import load_eval_questions
from app.evaluation.metrics import hit_at_k, keyword_recall, reciprocal_rank
from app.rag.retriever import Retriever


def evaluate_strategy(strategy: str, questions: list[dict] | None = None) -> dict:
    dataset = questions if questions is not None else load_eval_questions()
    retriever = Retriever()
    if not dataset:
        return {
            "strategy": strategy,
            "questions": 0,
            "hit_at_5": 0.0,
            "mrr": 0.0,
            "keyword_recall": 0.0,
            "avg_latency_ms": 0.0,
        }
    hits = []
    rr = []
    recalls = []
    latencies = []
    for item in dataset:
        started = time.perf_counter()
        results = retriever.search(item["question"], strategy=strategy, top_k=5)
        latency_ms = (time.perf_counter() - started) * 1000
        payload = [result.source_payload() for result in results]
        hits.append(hit_at_k(payload, item.get("expected_doc", ""), k=5))
        rr.append(reciprocal_rank(payload, item.get("expected_doc", "")))
        recalls.append(keyword_recall(payload, item.get("expected_keywords", [])))
        latencies.append(latency_ms)
    return {
        "strategy": strategy,
        "questions": len(dataset),
        "hit_at_5": round(sum(hits) / len(hits), 4),
        "mrr": round(sum(rr) / len(rr), 4),
        "keyword_recall": round(sum(recalls) / len(recalls), 4),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2),
    }


def compare_strategies(strategies: list[str] | None = None) -> dict:
    selected = strategies or ["semantic", "bm25", "hybrid", "hybrid_rerank", "graphrag", "hybrid_graph", "hybrid_graph_rerank"]
    questions = load_eval_questions()
    results = [evaluate_strategy(strategy, questions=questions) for strategy in selected]
    best = max(
        results,
        key=lambda item: (
            item["hit_at_5"] * 0.45
            + item["mrr"] * 0.35
            + item["keyword_recall"] * 0.20
        ),
        default=None,
    )
    return {
        "results": results,
        "best_strategy": best["strategy"] if best else settings.search_strategy,
    }
