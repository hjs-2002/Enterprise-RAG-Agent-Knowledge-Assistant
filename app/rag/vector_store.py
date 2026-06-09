from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from app.config import settings
from app.rag.schemas import Chunk, SearchResult


class LocalVectorStore:
    def __init__(self, directory: str | Path | None = None):
        self.directory = Path(directory or settings.vector_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.vector_path = self.directory / "vectors.npy"
        self.chunk_path = self.directory / "chunks.json"
        self.vectors = np.zeros((0, settings.embedding_dim), dtype=np.float32)
        self.chunks: list[Chunk] = []

    def add_documents(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        if not chunks:
            return
        vectors = np.asarray(embeddings, dtype=np.float32)
        if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
            raise ValueError("embeddings must have shape (len(chunks), dim)")
        if self.vectors.size == 0:
            self.vectors = vectors
        else:
            self.vectors = np.vstack([self.vectors, vectors])
        self.chunks.extend(chunks)

    def search(self, query_vector: np.ndarray, top_k: int = 5) -> list[SearchResult]:
        if not self.chunks or self.vectors.size == 0:
            return []
        query = np.asarray(query_vector, dtype=np.float32)
        query_norm = np.linalg.norm(query)
        if query_norm == 0:
            return []
        query = query / query_norm
        vector_norms = np.linalg.norm(self.vectors, axis=1)
        safe_norms = np.where(vector_norms == 0, 1.0, vector_norms)
        scores = (self.vectors @ query) / safe_norms
        top_indices = np.argsort(scores)[::-1][:top_k]
        results: list[SearchResult] = []
        for idx in top_indices:
            chunk = self.chunks[int(idx)]
            score = max(0.0, float(scores[int(idx)]))
            results.append(
                SearchResult(
                    id=chunk.id,
                    text=chunk.text,
                    source=chunk.source,
                    file_name=chunk.file_name,
                    file_type=chunk.file_type,
                    page=chunk.page,
                    score=score,
                    vector_score=score,
                    metadata=chunk.metadata,
                )
            )
        return results

    def save(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        np.save(self.vector_path, self.vectors)
        self.chunk_path.write_text(
            json.dumps([chunk.model_dump() for chunk in self.chunks], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load(self) -> None:
        if not self.vector_path.exists() or not self.chunk_path.exists():
            self.vectors = np.zeros((0, settings.embedding_dim), dtype=np.float32)
            self.chunks = []
            return
        self.vectors = np.load(self.vector_path).astype(np.float32)
        raw_chunks = json.loads(self.chunk_path.read_text(encoding="utf-8"))
        self.chunks = [Chunk(**item) for item in raw_chunks]

    def clear(self) -> None:
        self.vectors = np.zeros((0, settings.embedding_dim), dtype=np.float32)
        self.chunks = []
        for path in [self.vector_path, self.chunk_path]:
            if path.exists():
                path.unlink()
