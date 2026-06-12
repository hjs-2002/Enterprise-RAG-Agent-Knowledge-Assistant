from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod
from typing import Iterable

import numpy as np

from app.config import settings


def tokenize_for_embedding(text: str) -> list[str]:
    lower = text.lower()
    tokens = re.findall(r"[a-zA-Z0-9_]+", lower)
    cjk = re.findall(r"[\u4e00-\u9fff]", text)
    cjk_bigrams = ["".join(cjk[i : i + 2]) for i in range(max(0, len(cjk) - 1))]
    return tokens + cjk + cjk_bigrams


class EmbeddingProvider(ABC):
    dim: int

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> np.ndarray:
        raise NotImplementedError

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_texts([text])[0]


class HashingEmbeddingProvider(EmbeddingProvider):
    def __init__(self, dim: int = 384):
        self.dim = dim

    def _embed_one(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        tokens = tokenize_for_embedding(text)
        if not tokens:
            return vector
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            weight = 1.0 + math.log1p(len(token))
            vector[idx] += sign * weight
        norm = np.linalg.norm(vector)
        if norm > 0:
            vector = vector / norm
        return vector.astype(np.float32)

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        return np.vstack([self._embed_one(text) for text in texts]).astype(np.float32)


class SentenceTransformersEmbeddingProvider(EmbeddingProvider):
    def __init__(self, model_name: str | None = None):
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name or "sentence-transformers/all-MiniLM-L6-v2"
        self.model = SentenceTransformer(self.model_name)
        self.dim = self.model.get_sentence_embedding_dimension()

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        vectors = self.model.encode(texts, normalize_embeddings=True)
        return np.asarray(vectors, dtype=np.float32)


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    def __init__(
        self,
        model: str,
        dim: int = 384,
        batch_size: int = 10,
        send_dimensions: bool = True,
    ):
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for openai embeddings")
        self.model = model
        self.dim = dim
        self.batch_size = max(1, batch_size)
        self.send_dimensions = send_dimensions

    @staticmethod
    def _error_detail(response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                error = payload.get("error", payload)
                if isinstance(error, dict):
                    return str(error.get("message") or error.get("code") or error)
                return str(error)
        except ValueError:
            pass
        return response.text[:500] or "no response body"

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        import requests

        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)

        url = settings.openai_base_url.rstrip("/") + "/embeddings"
        headers = {
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            request_body: dict = {"model": self.model, "input": batch}
            if self.send_dimensions:
                request_body["dimensions"] = self.dim

            response = requests.post(
                url,
                headers=headers,
                json=request_body,
                timeout=60,
            )
            if not response.ok:
                detail = self._error_detail(response)
                raise RuntimeError(
                    f"Embedding API request failed with HTTP {response.status_code}: {detail}. "
                    f"model={self.model}, batch_size={len(batch)}, dimensions={self.dim}"
                )

            payload = response.json()
            batch_vectors = [
                item["embedding"]
                for item in sorted(payload.get("data", []), key=lambda item: item.get("index", 0))
            ]
            if len(batch_vectors) != len(batch):
                raise RuntimeError(
                    "Embedding API returned an unexpected number of vectors: "
                    f"expected {len(batch)}, received {len(batch_vectors)}"
                )
            vectors.extend(batch_vectors)

        result = np.asarray(vectors, dtype=np.float32)
        if result.ndim != 2 or result.shape != (len(texts), self.dim):
            actual_dim = result.shape[1] if result.ndim == 2 else "unknown"
            raise RuntimeError(
                f"Embedding dimension mismatch: configured EMBEDDING_DIM={self.dim}, "
                f"but API returned dimension {actual_dim}. Rebuild the Milvus collection "
                "after correcting EMBEDDING_DIM."
            )
        return result


def get_embedding_provider(provider: str | None = None) -> EmbeddingProvider:
    selected = (provider or settings.embedding_provider).lower()
    if selected == "local":
        return HashingEmbeddingProvider(dim=settings.embedding_dim)
    if selected == "sentence_transformers":
        try:
            return SentenceTransformersEmbeddingProvider(settings.embedding_model or None)
        except Exception:
            return HashingEmbeddingProvider(dim=settings.embedding_dim)
    if selected == "openai":
        return OpenAICompatibleEmbeddingProvider(
            model=settings.embedding_model or "text-embedding-v3",
            dim=settings.embedding_dim,
            batch_size=settings.embedding_batch_size,
            send_dimensions=settings.embedding_send_dimensions,
        )
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {selected}")
