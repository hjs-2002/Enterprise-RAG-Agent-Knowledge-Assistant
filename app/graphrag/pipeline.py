from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.graphrag.community import GraphCommunityBuilder
from app.graphrag.extractor import get_triple_extractor
from app.graphrag.graph_store import GraphStoreUnavailable, Neo4jGraphStore
from app.rag.schemas import Chunk


class GraphRAGPipeline:
    def __init__(self, store: Neo4jGraphStore | None = None) -> None:
        self.store = store or Neo4jGraphStore()
        self.extractor = get_triple_extractor()

    def build(self, chunks_path: str | Path | None = None, clear: bool = False) -> dict[str, Any]:
        started = time.perf_counter()
        if not settings.enable_graphrag:
            return {"ok": False, "error": "ENABLE_GRAPHRAG=false", "chunks_processed": 0}
        if not self.store.connect():
            return {"ok": False, "error": "Neo4j unavailable", **self.store.health_check(), "chunks_processed": 0}
        try:
            self.store.create_constraints()
            if clear:
                self.store.clear_graph()
                self.store.create_constraints()
            chunks = self._load_chunks(chunks_path or settings.processed_dir / "chunks.json")
            failed = 0
            relations_count = 0
            entity_names: set[str] = set()
            for chunk in chunks:
                try:
                    extraction = self.extractor.extract(chunk)
                    self.store.upsert_chunk(chunk)
                    for entity in extraction.entities:
                        self.store.upsert_entity(entity)
                        self.store.link_chunk_mentions_entity(chunk.id, entity)
                        entity_names.add(entity.normalized_name or entity.name)
                    for triple in extraction.triples:
                        self.store.upsert_relation(
                            triple.subject,
                            triple.relation,
                            triple.object,
                            {
                                "source_chunk_id": chunk.id,
                                "confidence": triple.confidence,
                                "file_name": chunk.file_name,
                                "page": chunk.page,
                                "evidence_text": triple.evidence_text,
                            },
                        )
                        relations_count += 1
                except Exception:
                    failed += 1
            community_result = GraphCommunityBuilder(self.store).build()
            counts = self.store.count_nodes()
            return {
                "ok": True,
                "chunks_processed": len(chunks),
                "entities_count": counts.get("entities", len(entity_names)),
                "relations_count": counts.get("relations", relations_count),
                "communities_count": counts.get("communities", community_result.get("communities", 0)),
                "failed_chunks": failed,
                "community_algorithm": community_result.get("algorithm"),
                "latency_ms": int((time.perf_counter() - started) * 1000),
            }
        except GraphStoreUnavailable as exc:
            return {"ok": False, "error": str(exc), "chunks_processed": 0}
        finally:
            self.store.close()

    def _load_chunks(self, path: str | Path) -> list[Chunk]:
        chunk_path = Path(path)
        if not chunk_path.exists():
            raise FileNotFoundError(f"chunks file not found: {chunk_path}")
        payload = json.loads(chunk_path.read_text(encoding="utf-8"))
        return [Chunk.model_validate(item) for item in payload]
