from __future__ import annotations

import re
from typing import Any

from app.config import settings
from app.graphrag.schemas import GraphCommunity, GraphEntity, RelationTriple, normalize_entity_name
from app.rag.schemas import Chunk, utc_now


class GraphStoreUnavailable(RuntimeError):
    """Raised when Neo4j is disabled or unavailable."""


class Neo4jGraphStore:
    def __init__(self) -> None:
        self.driver = None
        self._neo4j_error: str | None = None

    def connect(self) -> bool:
        if not settings.enable_graphrag:
            self._neo4j_error = "GraphRAG is disabled"
            return False
        try:
            from neo4j import GraphDatabase

            self.driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
            )
            self.driver.verify_connectivity()
            return True
        except Exception as exc:
            self.driver = None
            self._neo4j_error = str(exc)[:300]
            return False

    def close(self) -> None:
        if self.driver:
            self.driver.close()
        self.driver = None

    def health_check(self) -> dict[str, Any]:
        connected = self.connect()
        if connected:
            self.close()
        return {
            "enabled": settings.enable_graphrag,
            "connected": connected,
            "uri": settings.neo4j_uri,
            "database": settings.neo4j_database,
            "error": None if connected else self._neo4j_error,
        }

    def create_constraints(self) -> None:
        queries = [
            "CREATE CONSTRAINT entity_name IF NOT EXISTS FOR (e:Entity) REQUIRE e.normalized_name IS UNIQUE",
            "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE",
            "CREATE CONSTRAINT community_id IF NOT EXISTS FOR (c:Community) REQUIRE c.community_id IS UNIQUE",
        ]
        for query in queries:
            self._execute(query, {})

    def clear_graph(self) -> None:
        self._execute("MATCH (n) DETACH DELETE n", {})

    def upsert_chunk(self, chunk: Chunk, user_id: str | None = None) -> None:
        self._execute(
            """
            MERGE (c:Chunk {chunk_id: $chunk_id})
            SET c.text = $text,
                c.file_name = $file_name,
                c.source = $source,
                c.page = $page,
                c.chunk_index = $chunk_index,
                c.user_id = $user_id,
                c.created_at = coalesce(c.created_at, $created_at),
                c.updated_at = $updated_at
            """,
            {
                "chunk_id": chunk.id,
                "text": chunk.text,
                "file_name": chunk.file_name,
                "source": chunk.source,
                "page": chunk.page,
                "chunk_index": chunk.chunk_index,
                "user_id": user_id,
                "created_at": chunk.created_at,
                "updated_at": utc_now(),
            },
        )

    def upsert_entity(self, entity: GraphEntity) -> None:
        self._execute(
            """
            MERGE (e:Entity {normalized_name: $normalized_name})
            SET e.name = coalesce(e.name, $name),
                e.entity_type = coalesce(e.entity_type, $entity_type),
                e.source_count = coalesce(e.source_count, 0) + 1,
                e.created_at = coalesce(e.created_at, $now),
                e.updated_at = $now
            """,
            {
                "name": entity.name,
                "normalized_name": entity.normalized_name or normalize_entity_name(entity.name),
                "entity_type": entity.entity_type,
                "now": utc_now(),
            },
        )

    def upsert_relation(self, subject: str, relation: str, obj: str, metadata: dict[str, Any]) -> None:
        relation_type = relation or "关联"
        self._execute(
            """
            MERGE (s:Entity {normalized_name: $subject_key})
            SET s.name = coalesce(s.name, $subject_name),
                s.entity_type = coalesce(s.entity_type, "other"),
                s.created_at = coalesce(s.created_at, $now),
                s.updated_at = $now
            MERGE (o:Entity {normalized_name: $object_key})
            SET o.name = coalesce(o.name, $object_name),
                o.entity_type = coalesce(o.entity_type, "other"),
                o.created_at = coalesce(o.created_at, $now),
                o.updated_at = $now
            MERGE (s)-[r:RELATION {relation_type: $relation_type, source_chunk_id: $source_chunk_id}]->(o)
            SET r.confidence = $confidence,
                r.file_name = $file_name,
                r.page = $page,
                r.evidence_text = $evidence_text,
                r.updated_at = $now
            """,
            {
                "subject_key": normalize_entity_name(subject),
                "subject_name": subject,
                "object_key": normalize_entity_name(obj),
                "object_name": obj,
                "relation_type": relation_type,
                "source_chunk_id": metadata.get("source_chunk_id"),
                "confidence": float(metadata.get("confidence", 0.5)),
                "file_name": metadata.get("file_name"),
                "page": metadata.get("page"),
                "evidence_text": metadata.get("evidence_text", ""),
                "now": utc_now(),
            },
        )

    def link_chunk_mentions_entity(self, chunk_id: str, entity: GraphEntity | str) -> None:
        name = entity.name if isinstance(entity, GraphEntity) else entity
        self._execute(
            """
            MATCH (c:Chunk {chunk_id: $chunk_id})
            MATCH (e:Entity {normalized_name: $entity_key})
            MERGE (c)-[:MENTIONS]->(e)
            """,
            {"chunk_id": chunk_id, "entity_key": normalize_entity_name(name)},
        )

    def get_neighbors(self, entity_name: str, depth: int | None = None) -> list[dict[str, Any]]:
        depth_value = max(1, min(int(depth or settings.graph_local_depth), 4))
        query = f"""
        MATCH path=(e:Entity)-[rels:RELATION*1..{depth_value}]-(n:Entity)
        WHERE e.normalized_name CONTAINS $entity_key OR e.name CONTAINS $entity_name
        UNWIND rels AS r
        WITH DISTINCT startNode(r) AS s, endNode(r) AS o, r
        RETURN s.name AS subject, r.relation_type AS relation, o.name AS object,
               r.confidence AS confidence, r.source_chunk_id AS source_chunk_id,
               r.file_name AS file_name, r.page AS page, r.evidence_text AS evidence_text
        LIMIT 80
        """
        return self._query(query, {"entity_key": normalize_entity_name(entity_name), "entity_name": entity_name})

    def search_entities_by_keyword(self, query: str, top_k: int = 8) -> list[dict[str, Any]]:
        terms = self._query_terms(query)
        return self._query(
            """
            MATCH (e:Entity)
            WHERE any(term IN $terms WHERE toLower(e.name) CONTAINS toLower(term)
               OR e.normalized_name CONTAINS toLower(term))
            RETURN e.name AS name, e.normalized_name AS normalized_name, e.entity_type AS entity_type, e.source_count AS source_count
            ORDER BY e.source_count DESC
            LIMIT $top_k
            """,
            {"terms": terms, "top_k": top_k},
        )

    def _query_terms(self, query: str) -> list[str]:
        raw = (query or "").strip()
        terms: list[str] = []
        if raw:
            terms.append(raw)
        domain_terms = [
            "数据库",
            "备份",
            "运维",
            "系统",
            "安全",
            "生产",
            "告警",
            "恢复",
            "RPO",
            "RTO",
            "VPN",
            "MFA",
        ]
        terms.extend(term for term in domain_terms if term.lower() in raw.lower())
        terms.extend(re.findall(r"[A-Za-z][A-Za-z0-9_\-]{1,}", raw))
        cjk_segments = re.findall(r"[\u4e00-\u9fa5]{2,}", raw)
        stopwords = {"哪些", "有关", "什么", "如何", "主要", "整体", "总结", "策略", "情况"}
        for segment in cjk_segments:
            if segment not in stopwords:
                terms.append(segment)
            for size in range(min(6, len(segment)), 1, -1):
                for start in range(0, len(segment) - size + 1):
                    part = segment[start : start + size]
                    if part not in stopwords:
                        terms.append(part)
        synonyms = {
            "数据库": ["database", "databases", "core databases", "核心数据库"],
            "备份": ["backup", "backups", "restore", "recovery", "RPO", "RTO"],
            "运维": ["it operations", "operations", "ops"],
            "系统": ["system", "systems", "service", "services"],
            "安全": ["security", "access control", "mfa", "vpn"],
            "生产": ["production", "production service"],
            "告警": ["alert", "alerts", "monitoring"],
        }
        for term in list(terms):
            for key, values in synonyms.items():
                if key in term:
                    terms.extend(values)
        seen = set()
        output = []
        for term in terms:
            normalized = normalize_entity_name(term)
            if len(normalized) < settings.graph_entity_min_len or normalized in seen:
                continue
            seen.add(normalized)
            output.append(term)
        output.sort(key=lambda item: (0 if item in domain_terms else 1, len(item)))
        return output[:80] or [raw]

    def get_chunk_sources_by_entities(self, entity_names: list[str]) -> list[dict[str, Any]]:
        keys = [normalize_entity_name(name) for name in entity_names]
        return self._query(
            """
            MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)
            WHERE e.normalized_name IN $keys
            RETURN DISTINCT c.chunk_id AS chunk_id, c.text AS text, c.file_name AS file_name,
                   c.source AS source, c.page AS page, c.chunk_index AS chunk_index
            LIMIT 20
            """,
            {"keys": keys},
        )

    def upsert_community(self, community: GraphCommunity) -> None:
        self._execute(
            """
            MERGE (c:Community {community_id: $community_id})
            SET c.title = $title,
                c.summary = $summary,
                c.size = $size,
                c.level = $level,
                c.created_at = coalesce(c.created_at, $created_at),
                c.updated_at = $updated_at
            """,
            {
                "community_id": community.community_id,
                "title": community.title,
                "summary": community.summary,
                "size": community.size,
                "level": community.level,
                "created_at": community.created_at,
                "updated_at": utc_now(),
            },
        )

    def link_entity_community(self, entity: str, community_id: str) -> None:
        self._execute(
            """
            MATCH (e:Entity {normalized_name: $entity_key})
            MATCH (c:Community {community_id: $community_id})
            MERGE (e)-[:IN_COMMUNITY]->(c)
            """,
            {"entity_key": normalize_entity_name(entity), "community_id": community_id},
        )

    def link_chunk_community(self, chunk_id: str, community_id: str) -> None:
        self._execute(
            """
            MATCH (ch:Chunk {chunk_id: $chunk_id})
            MATCH (co:Community {community_id: $community_id})
            MERGE (ch)-[:SUPPORTS]->(co)
            """,
            {"chunk_id": chunk_id, "community_id": community_id},
        )

    def get_community_summaries(self, query: str, top_k: int | None = None) -> list[dict[str, Any]]:
        top = top_k or settings.graph_global_top_k
        return self._query(
            """
            MATCH (c:Community)
            OPTIONAL MATCH (e:Entity)-[:IN_COMMUNITY]->(c)
            WITH c, collect(e.name)[..8] AS entities
            WHERE toLower(c.title) CONTAINS toLower($query)
               OR toLower(c.summary) CONTAINS toLower($query)
               OR size([name IN entities WHERE toLower(name) CONTAINS toLower($query)]) > 0
               OR $query = ''
            RETURN c.community_id AS community_id, c.title AS title, c.summary AS summary,
                   c.size AS size, c.level AS level, entities AS entities
            ORDER BY c.size DESC
            LIMIT $top_k
            """,
            {"query": query, "top_k": top},
        )

    def fetch_entities_relations(self) -> dict[str, list[dict[str, Any]]]:
        entities = self._query("MATCH (e:Entity) RETURN e.name AS name, e.normalized_name AS normalized_name", {})
        relations = self._query(
            """
            MATCH (s:Entity)-[r:RELATION]->(o:Entity)
            RETURN s.name AS subject, o.name AS object, r.relation_type AS relation,
                   r.confidence AS confidence, r.evidence_text AS evidence_text,
                   r.source_chunk_id AS source_chunk_id, r.file_name AS file_name, r.page AS page
            """,
            {},
        )
        return {"entities": entities, "relations": relations}

    def count_nodes(self) -> dict[str, int]:
        rows = self._query(
            """
            RETURN
              count { MATCH (:Entity) } AS entities,
              count { MATCH ()-[:RELATION]->() } AS relations,
              count { MATCH (:Community) } AS communities,
              count { MATCH (:Chunk) } AS chunks
            """,
            {},
        )
        return rows[0] if rows else {"entities": 0, "relations": 0, "communities": 0, "chunks": 0}

    def _session(self):
        if not self.driver:
            if not self.connect():
                raise GraphStoreUnavailable(self._neo4j_error or "Neo4j is unavailable")
        return self.driver.session(database=settings.neo4j_database)

    def _execute(self, query: str, params: dict[str, Any]) -> None:
        with self._session() as session:
            session.run(query, params).consume()

    def _query(self, query: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        with self._session() as session:
            return [dict(record) for record in session.run(query, params)]
