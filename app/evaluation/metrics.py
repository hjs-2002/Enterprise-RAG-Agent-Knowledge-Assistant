from __future__ import annotations


def hit_at_k(results: list[dict], expected_doc: str, k: int = 5) -> float:
    expected = expected_doc.lower()
    for result in results[:k]:
        if expected in result.get("file_name", "").lower() or expected in result.get("source", "").lower():
            return 1.0
    return 0.0


def reciprocal_rank(results: list[dict], expected_doc: str) -> float:
    expected = expected_doc.lower()
    for index, result in enumerate(results, start=1):
        if expected in result.get("file_name", "").lower() or expected in result.get("source", "").lower():
            return 1.0 / index
    return 0.0


def keyword_recall(results: list[dict], expected_keywords: list[str]) -> float:
    if not expected_keywords:
        return 0.0
    text = "\n".join(result.get("text", "") for result in results).lower()
    hits = 0
    for keyword in expected_keywords:
        if keyword.lower() in text:
            hits += 1
    return hits / len(expected_keywords)
