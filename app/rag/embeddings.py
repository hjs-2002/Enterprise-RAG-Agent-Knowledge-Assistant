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
    def __init__(self, model: str, dim: int = 384):
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for openai embeddings")
        self.model = model
        self.dim = dim

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        import requests

        url = settings.openai_base_url.rstrip("/") + "/embeddings"
        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            json={"model": self.model, "input": texts},
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        vectors = [item["embedding"] for item in payload["data"]]
        return np.asarray(vectors, dtype=np.float32)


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
        )
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {selected}")
