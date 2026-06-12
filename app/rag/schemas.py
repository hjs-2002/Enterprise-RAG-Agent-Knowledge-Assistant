from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Document(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    text: str
    source: str
    file_name: str
    file_type: str
    page: int | None = None
    created_at: str = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Chunk(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    document_id: str
    chunk_index: int
    text: str
    source: str
    file_name: str
    file_type: str
    page: int | None = None
    created_at: str = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResult(BaseModel):
    id: str
    text: str
    source: str
    file_name: str
    file_type: str
    page: int | None = None
    score: float
    vector_score: float | None = None
    bm25_score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def source_payload(self) -> dict[str, Any]:
        text = self.text
        if self.metadata.get("answer"):
            text = f"答案：{self.metadata['answer']}"
        return {
            "file_name": self.file_name,
            "page": self.page,
            "score": round(float(self.score), 4),
            "text": text[:500],
            "source": self.source,
            "file_type": self.file_type,
            "metadata": self.metadata,
            "source_type": self.metadata.get("source_type", "vector"),
            "relation_path": self.metadata.get("relation_path"),
            "community_id": self.metadata.get("community_id"),
        }


class GuardrailDecision(BaseModel):
    allowed: bool
    answer_status: str
    retrieval_confidence: float
    message: str
