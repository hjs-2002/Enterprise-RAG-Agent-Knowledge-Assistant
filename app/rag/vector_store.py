from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

import numpy as np

from app.config import settings
from app.rag.schemas import Chunk, SearchResult


class VectorStore(Protocol):
    def add_documents(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        ...

    def search(self, query_vector: np.ndarray, top_k: int = 5) -> list[SearchResult]:
        ...

    def save(self) -> None:
        ...

    def load(self) -> None:
        ...

    def clear(self) -> None:
        ...


def _normalize_vectors(vectors: np.ndarray) -> np.ndarray:
    array = np.asarray(vectors, dtype=np.float32)
    if array.ndim == 1:
        norm = np.linalg.norm(array)
        return array / norm if norm > 0 else array
    norms = np.linalg.norm(array, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return array / norms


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


class MilvusVectorStore:
    def __init__(self, collection_name: str | None = None):
        self.collection_name = collection_name or settings.milvus_collection
        self.client = None

    def _connect(self):
        if self.client is not None:
            return self.client
        try:
            from pymilvus import MilvusClient
        except Exception as exc:
            raise RuntimeError(
                "Milvus backend requires pymilvus. Install dependencies with: pip install -r requirements.txt"
            ) from exc

        scheme = "https" if settings.milvus_secure else "http"
        kwargs = {"uri": f"{scheme}://{settings.milvus_host}:{settings.milvus_port}"}
        if settings.milvus_user:
            kwargs["user"] = settings.milvus_user
        if settings.milvus_password:
            kwargs["password"] = settings.milvus_password
        self.client = MilvusClient(**kwargs)
        return self.client

    def _ensure_collection(self) -> None:
        from pymilvus import DataType, MilvusClient

        client = self._connect()
        if client.has_collection(self.collection_name):
            return

        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field(
            field_name="id",
            datatype=DataType.VARCHAR,
            is_primary=True,
            max_length=256,
        )
        schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=8192)
        schema.add_field(field_name="source", datatype=DataType.VARCHAR, max_length=1024)
        schema.add_field(field_name="file_name", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="file_type", datatype=DataType.VARCHAR, max_length=64)
        schema.add_field(field_name="page", datatype=DataType.INT64)
        schema.add_field(
            field_name="metadata_json",
            datatype=DataType.VARCHAR,
            max_length=65535,
        )
        schema.add_field(
            field_name="embedding",
            datatype=DataType.FLOAT_VECTOR,
            dim=settings.embedding_dim,
        )

        index_params = MilvusClient.prepare_index_params()
        index_params.add_index(
            field_name="embedding",
            index_type=settings.milvus_index_type,
            metric_type="IP",
            params={"nlist": 128},
        )
        client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
            index_params=index_params,
        )

    def add_documents(self, chunks: list[Chunk], embeddings: np.ndarray) -> None:
        if not chunks:
            return
        vectors = _normalize_vectors(np.asarray(embeddings, dtype=np.float32))
        if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
            raise ValueError("embeddings must have shape (len(chunks), dim)")
        if vectors.shape[1] != settings.embedding_dim:
            raise ValueError(
                f"Embedding dimension {vectors.shape[1]} does not match "
                f"EMBEDDING_DIM={settings.embedding_dim}"
            )

        self._ensure_collection()
        rows = [
            {
                "id": chunk.id,
                "text": chunk.text[:8192],
                "source": chunk.source[:1024],
                "file_name": chunk.file_name[:512],
                "file_type": chunk.file_type[:64],
                "page": chunk.page if chunk.page is not None else -1,
                "metadata_json": json.dumps(chunk.metadata, ensure_ascii=False)[:65535],
                "embedding": vector.tolist(),
            }
            for chunk, vector in zip(chunks, vectors)
        ]
        self._connect().insert(collection_name=self.collection_name, data=rows)

    def search(self, query_vector: np.ndarray, top_k: int = 5) -> list[SearchResult]:
        self._ensure_collection()
        client = self._connect()
        client.load_collection(collection_name=self.collection_name)
        query = _normalize_vectors(np.asarray(query_vector, dtype=np.float32)).tolist()
        if len(query) != settings.embedding_dim:
            raise ValueError(
                f"Query dimension {len(query)} does not match EMBEDDING_DIM={settings.embedding_dim}"
            )
        hits = client.search(
            collection_name=self.collection_name,
            data=[query],
            anns_field="embedding",
            search_params={"metric_type": "IP", "params": {"nprobe": 10}},
            limit=top_k,
            output_fields=[
                "text",
                "source",
                "file_name",
                "file_type",
                "page",
                "metadata_json",
            ],
        )
        results: list[SearchResult] = []
        for hit in hits[0] if hits else []:
            entity = hit.get("entity", {})
            metadata_json = entity.get("metadata_json") or "{}"
            try:
                metadata = json.loads(metadata_json)
            except json.JSONDecodeError:
                metadata = {}
            page = entity.get("page")
            results.append(
                SearchResult(
                    id=str(hit.get("id", "")),
                    text=entity.get("text") or "",
                    source=entity.get("source") or "",
                    file_name=entity.get("file_name") or "",
                    file_type=entity.get("file_type") or "",
                    page=None if page in {-1, None} else int(page),
                    score=max(0.0, float(hit.get("distance", 0.0))),
                    vector_score=max(0.0, float(hit.get("distance", 0.0))),
                    metadata=metadata,
                )
            )
        return results

    def save(self) -> None:
        if self.client is not None and self.client.has_collection(self.collection_name):
            self.client.flush(collection_name=self.collection_name)

    def load(self) -> None:
        self._ensure_collection()
        self._connect().load_collection(collection_name=self.collection_name)

    def clear(self) -> None:
        client = self._connect()
        if client.has_collection(self.collection_name):
            client.drop_collection(self.collection_name)


def get_vector_store() -> VectorStore:
    backend = settings.vector_backend.lower()
    if backend == "local":
        return LocalVectorStore()
    if backend == "milvus":
        return MilvusVectorStore()
    raise ValueError(f"Unknown VECTOR_BACKEND: {settings.vector_backend}")
