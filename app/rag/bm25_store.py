from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from app.config import settings
from app.rag.schemas import Chunk, SearchResult


def bm25_tokenize(text: str) -> list[str]:
    lower = text.lower()
    words = re.findall(r"[a-zA-Z0-9_]+", lower)
    chars = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = ["".join(chars[i : i + 2]) for i in range(max(0, len(chars) - 1))]
    return words + chars + bigrams


class BM25Store:
    def __init__(self, directory: str | Path | None = None, k1: float = 1.5, b: float = 0.75):
        self.directory = Path(directory or settings.vector_dir)
        self.path = self.directory / "bm25_chunks.json"
        self.k1 = k1
        self.b = b
        self.chunks: list[Chunk] = []
        self.doc_tokens: list[list[str]] = []
        self.doc_freq: dict[str, int] = {}
        self.avgdl = 0.0

    def build(self, chunks: list[Chunk]) -> None:
        self.chunks = list(chunks)
        self.doc_tokens = [bm25_tokenize(chunk.text) for chunk in self.chunks]
        freqs: dict[str, int] = defaultdict(int)
        for tokens in self.doc_tokens:
            for token in set(tokens):
                freqs[token] += 1
        self.doc_freq = dict(freqs)
        self.avgdl = (
            sum(len(tokens) for tokens in self.doc_tokens) / len(self.doc_tokens)
            if self.doc_tokens
            else 0.0
        )

    def _idf(self, token: str) -> float:
        n = len(self.doc_tokens)
        df = self.doc_freq.get(token, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5)) if n else 0.0

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        if not self.chunks:
            return []
        query_tokens = bm25_tokenize(query)
        if not query_tokens:
            return []
        query_counter = Counter(query_tokens)
        scored: list[tuple[int, float]] = []
        for idx, tokens in enumerate(self.doc_tokens):
            if not tokens:
                continue
            frequencies = Counter(tokens)
            score = 0.0
            dl = len(tokens)
            for token, qf in query_counter.items():
                tf = frequencies.get(token, 0)
                if tf == 0:
                    continue
                denom = tf + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1.0))
                score += self._idf(token) * (tf * (self.k1 + 1) / denom) * qf
            if score > 0:
                scored.append((idx, float(score)))
        scored.sort(key=lambda item: item[1], reverse=True)
        results: list[SearchResult] = []
        for idx, score in scored[:top_k]:
            chunk = self.chunks[idx]
            results.append(
                SearchResult(
                    id=chunk.id,
                    text=chunk.text,
                    source=chunk.source,
                    file_name=chunk.file_name,
                    file_type=chunk.file_type,
                    page=chunk.page,
                    score=score,
                    bm25_score=score,
                    metadata=chunk.metadata,
                )
            )
        return results

    def save(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps([chunk.model_dump() for chunk in self.chunks], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load(self) -> None:
        if not self.path.exists():
            self.build([])
            return
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.build([Chunk(**item) for item in raw])

    def clear(self) -> None:
        self.build([])
        if self.path.exists():
            self.path.unlink()
