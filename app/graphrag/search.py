from __future__ import annotations

import hashlib
import re
import time
from typing import Any

from app.config import settings
from app.graphrag.graph_store import GraphStoreUnavailable, Neo4jGraphStore
from app.graphrag.schemas import GraphSearchResult
from app.rag.schemas import SearchResult

GLOBAL_HINTS = ["整体", "总结", "主要", "有哪些主题", "概览", "总体", "全局", "情况如何", "覆盖哪些"]


def classify_graph_search(query: str, explicit: str = "auto") -> str:
    selected = (explicit or "auto").lower()
    if selected in {"local", "global"}:
        return selected
    if selected == "graph_local":
        return "local"
    if selected == "graph_global":
        return "global"
    if any(token in query for token in GLOBAL_HINTS):
        return "global"
    return "local"


def _stable_id(prefix: str, value: str) -> str:
    return f"{prefix}-{hashlib.md5(value.encode('utf-8')).hexdigest()[:16]}"


class GraphRAGSearcher:
    def __init__(self, store: Neo4jGraphStore | None = None) -> None:
        self.store = store or Neo4jGraphStore()

    def health(self) -> dict[str, Any]:
        return self.store.health_check()

    def search(self, query: str, search_type: str = "auto", top_k: int | None = None) -> GraphSearchResult:
        started = time.perf_counter()
        if not settings.enable_graphrag:
            return GraphSearchResult(search_type=classify_graph_search(query, search_type), confidence=0.0)
        try:
            selected = classify_graph_search(query, search_type)
            if selected == "global":
                result = self._global_search(query, top_k or settings.graph_global_top_k)
            else:
                result = self._local_search(query, top_k or settings.graph_local_top_k)
            result_dict = result.model_dump()
            result_dict["latency_ms"] = int((time.perf_counter() - started) * 1000)
            return GraphSearchResult(**{key: value for key, value in result_dict.items() if key in GraphSearchResult.model_fields})
        except GraphStoreUnavailable:
            return GraphSearchResult(search_type=classify_graph_search(query, search_type), confidence=0.0)

    def to_search_results(self, query: str, search_type: str = "auto", top_k: int | None = None) -> list[SearchResult]:
        result = self.search(query, search_type=search_type, top_k=top_k)
        converted: list[SearchResult] = []
        for idx, source in enumerate(result.sources[: top_k or settings.top_k], start=1):
            text = source.get("text") or result.answer_context
            converted.append(
                SearchResult(
                    id=source.get("chunk_id") or _stable_id("graph", text + str(idx)),
                    text=text,
                    source=source.get("source") or "neo4j",
                    file_name=source.get("file_name") or "Neo4j Graph",
                    file_type=source.get("file_type") or "graph",
                    page=source.get("page"),
                    score=float(source.get("score", result.confidence or 0.0)),
                    metadata={
                        "source_type": "graph",
                        "graph_search_type": result.search_type,
                        "graph_context": result.answer_context,
                        "relation_path": source.get("relation_path"),
                        "community_id": source.get("community_id"),
                        "entities": result.entities,
                        "triples": result.triples,
                        "communities": result.communities,
                    },
                )
            )
        if not converted and result.answer_context:
            converted.append(
                SearchResult(
                    id=_stable_id("graph", result.answer_context),
                    text=result.answer_context,
                    source="neo4j",
                    file_name="Neo4j Graph",
                    file_type="graph",
                    page=None,
                    score=result.confidence,
                    metadata={"source_type": "graph", "graph_search_type": result.search_type, "graph_context": result.answer_context},
                )
            )
        return converted

    def _local_search(self, query: str, top_k: int) -> GraphSearchResult:
        entities = self.store.search_entities_by_keyword(query, top_k=top_k)
        entity_names = [item["name"] for item in entities]
        triples: list[dict[str, Any]] = []
        for entity in entity_names[:5]:
            triples.extend(self.store.get_neighbors(entity, settings.graph_local_depth))
        deduped = []
        seen = set()
        for triple in triples:
            key = (triple.get("subject"), triple.get("relation"), triple.get("object"), triple.get("source_chunk_id"))
            if key in seen:
                continue
            seen.add(key)
            deduped.append(triple)
        triples = deduped[:top_k]
        source_entities = list({name for triple in triples for name in [triple.get("subject"), triple.get("object")] if name} | set(entity_names))
        sources = self.store.get_chunk_sources_by_entities(source_entities)[:top_k]
        enriched_sources = []
        for source in sources:
            related = [t for t in triples if t.get("source_chunk_id") == source.get("chunk_id")]
            relation_path = "；".join(f"{t.get('subject')}-{t.get('relation')}-{t.get('object')}" for t in related[:3])
            enriched_sources.append({**source, "score": 0.72 if related else 0.55, "source_type": "graph", "relation_path": relation_path})
        context = self._format_local_context(triples, entity_names)
        confidence = max([float(item.get("confidence") or 0.0) for item in triples], default=0.0)
        if not confidence and entity_names:
            confidence = 0.45
        return GraphSearchResult(
            search_type="local",
            answer_context=context,
            entities=entity_names,
            triples=triples,
            sources=enriched_sources,
            confidence=round(confidence, 4),
        )

    def _global_search(self, query: str, top_k: int) -> GraphSearchResult:
        communities = self.store.get_community_summaries(self._keyword(query), top_k=top_k)
        if not communities:
            communities = self.store.get_community_summaries("", top_k=top_k)
        context_lines = []
        sources = []
        for community in communities:
            context_lines.append(
                f"[community:{community.get('community_id')}] {community.get('title')}\n{community.get('summary')}"
            )
            sources.append(
                {
                    "chunk_id": community.get("community_id"),
                    "file_name": "Neo4j Community Summary",
                    "source": "neo4j",
                    "file_type": "graph_community",
                    "page": None,
                    "text": community.get("summary", ""),
                    "score": 0.68,
                    "source_type": "graph",
                    "community_id": community.get("community_id"),
                }
            )
        confidence = 0.68 if communities else 0.0
        return GraphSearchResult(
            search_type="global",
            answer_context="\n\n".join(context_lines),
            communities=communities,
            entities=[entity for item in communities for entity in item.get("entities", [])][:20],
            sources=sources,
            confidence=confidence,
        )

    def _format_local_context(self, triples: list[dict[str, Any]], entities: list[str]) -> str:
        if not triples:
            return ""
        lines = ["【知识图谱实体】" + "、".join(entities[:12]), "【知识图谱关系】"]
        for idx, triple in enumerate(triples[: settings.graph_local_top_k], start=1):
            evidence = triple.get("evidence_text") or ""
            lines.append(
                f"{idx}. {triple.get('subject')} -[{triple.get('relation')}]-> {triple.get('object')} "
                f"(confidence={float(triple.get('confidence') or 0):.2f}, source={triple.get('file_name')})\n证据：{evidence}"
            )
        return "\n".join(lines)

    def _keyword(self, query: str) -> str:
        tokens = re.findall(r"[A-Za-z][A-Za-z0-9_\-]{1,}|[\u4e00-\u9fa5]{2,}", query or "")
        if not tokens:
            return ""
        return max(tokens, key=len)
