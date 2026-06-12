from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from app.rag.schemas import utc_now


def normalize_entity_name(name: str) -> str:
    value = re.sub(r"\s+", " ", (name or "").strip())
    value = value.strip("，。；;:：、,.()[]{}<>《》'\"")
    return value.lower()


class GraphEntity(BaseModel):
    name: str
    entity_type: str = "other"
    normalized_name: str | None = None

    def model_post_init(self, __context: Any) -> None:
        if not self.normalized_name:
            self.normalized_name = normalize_entity_name(self.name)


class RelationTriple(BaseModel):
    subject: str
    relation: str
    object: str
    confidence: float = 0.5
    evidence_text: str = ""
    subject_type: str = "other"
    object_type: str = "other"

    @property
    def key(self) -> tuple[str, str, str]:
        return (
            normalize_entity_name(self.subject),
            normalize_entity_name(self.relation),
            normalize_entity_name(self.object),
        )


class GraphExtractionResult(BaseModel):
    chunk_id: str
    entities: list[GraphEntity] = Field(default_factory=list)
    triples: list[RelationTriple] = Field(default_factory=list)
    extractor: str = "rule_based"
    error: str | None = None


class GraphCommunity(BaseModel):
    community_id: str
    title: str
    summary: str
    size: int = 0
    level: int = 0
    entities: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now)


class GraphSearchResult(BaseModel):
    search_type: str
    answer_context: str = ""
    entities: list[str] = Field(default_factory=list)
    triples: list[dict[str, Any]] = Field(default_factory=list)
    communities: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    confidence: float = 0.0
