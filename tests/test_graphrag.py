from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import settings
from app.graphrag.extractor import LLMTripleExtractor, RuleBasedTripleExtractor
from app.graphrag.graph_store import Neo4jGraphStore
from app.graphrag.schemas import GraphEntity, RelationTriple, normalize_entity_name
from app.graphrag.search import classify_graph_search
from app.main import app
from app.rag.retriever import Retriever
from app.rag.schemas import Chunk, SearchResult


class BrokenLLM:
    def chat(self, messages, contexts=None):
        class Result:
            answer = "not json"
            status = "answered"
            error = None

        return Result()


def test_graph_schema_normalization():
    entity = GraphEntity(name="  Neo4j 平台  ", entity_type="system")
    triple = RelationTriple(subject="A 系统", relation="依赖", object="Neo4j 平台")
    assert entity.normalized_name == "neo4j 平台"
    assert triple.key == ("a 系统", "依赖", "neo4j 平台")
    assert normalize_entity_name(" 数据库。") == "数据库"


def test_rule_based_triple_extractor_offline():
    chunk = Chunk(
        document_id="doc1",
        chunk_index=0,
        text="运维团队负责数据库备份。AI 平台依赖 Milvus 服务。",
        source="demo",
        file_name="demo.md",
        file_type="md",
    )
    result = RuleBasedTripleExtractor().extract(chunk)
    assert result.entities
    assert result.triples
    assert result.triples[0].confidence >= 0.4


def test_llm_extractor_json_failure_fallback(monkeypatch):
    monkeypatch.setattr(settings, "disable_remote_llm", False)
    chunk = Chunk(
        document_id="doc1",
        chunk_index=0,
        text="IT 团队负责 VPN 管理。",
        source="demo",
        file_name="demo.md",
        file_type="md",
    )
    result = LLMTripleExtractor(llm=BrokenLLM()).extract(chunk)
    assert result.extractor == "rule_based"
    assert result.error and "parse" in result.error.lower()
    assert result.triples


def test_graph_store_unavailable_does_not_raise(monkeypatch):
    monkeypatch.setattr(settings, "enable_graphrag", False)
    health = Neo4jGraphStore().health_check()
    assert health["enabled"] is False
    assert health["connected"] is False


def test_graph_search_type_classification():
    assert classify_graph_search("公司 AI 平台整体建设情况如何？") == "global"
    assert classify_graph_search("数据库备份策略和哪些系统有关？") == "local"
    assert classify_graph_search("x", "graph_global") == "global"


def test_hybrid_graph_fallback_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "enable_graphrag", False)

    class DummyRetriever(Retriever):
        def __init__(self):
            pass

        def _hybrid(self, query, top_k):
            return [
                SearchResult(
                    id="doc1",
                    text="数据库每六小时备份一次。",
                    source="demo",
                    file_name="demo.md",
                    file_type="md",
                    score=0.9,
                )
            ]

        def _semantic(self, query, top_k):
            return []

        def _bm25(self, query, top_k):
            return []

    results = DummyRetriever().search("数据库备份", strategy="hybrid_graph", top_k=1)
    assert results and results[0].id == "doc1"


def test_graph_health_api():
    client = TestClient(app)
    response = client.get("/graph/health")
    assert response.status_code == 200
    assert "enabled" in response.json()


def test_graph_source_payload_keeps_source_type():
    result = SearchResult(
        id="graph-1",
        text="A 系统依赖 B 服务。",
        source="neo4j",
        file_name="Neo4j Graph",
        file_type="graph",
        score=0.7,
        metadata={"source_type": "graph", "relation_path": "A-依赖-B", "community_id": "c1"},
    )
    payload = result.source_payload()
    assert payload["source_type"] == "graph"
    assert payload["relation_path"] == "A-依赖-B"
    assert payload["community_id"] == "c1"


def test_graph_strategy_low_confidence_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "enable_graphrag", False)

    class DummyRetriever(Retriever):
        def __init__(self):
            pass

    results = DummyRetriever().search("不存在的图谱问题", strategy="graph_local", top_k=3)
    assert results == []


def test_hybrid_graph_rerank_keeps_graph_context(monkeypatch):
    monkeypatch.setattr(settings, "enable_graphrag", True)

    class DropGraphReranker:
        def rerank(self, query, results, top_k):
            return [item for item in results if item.metadata.get("source_type") != "graph"][:top_k]

    class DummyRetriever(Retriever):
        def __init__(self):
            self.reranker = DropGraphReranker()

        def _graph(self, query, search_type, top_k):
            return [
                SearchResult(
                    id="graph-1",
                    text="核心数据库 -[备份周期]-> 六小时",
                    source="neo4j",
                    file_name="Neo4j Graph",
                    file_type="graph",
                    score=0.9,
                    metadata={"source_type": "graph", "graph_context": "核心数据库 -[备份周期]-> 六小时"},
                )
            ]

        def _semantic(self, query, top_k):
            return [
                SearchResult(
                    id="doc-1",
                    text="核心数据库每六小时备份一次。",
                    source="demo",
                    file_name="demo.md",
                    file_type="md",
                    score=0.8,
                )
            ]

        def _bm25(self, query, top_k):
            return []

    results = DummyRetriever().search("核心数据库多久备份一次？", strategy="hybrid_graph_rerank", top_k=2)
    assert any(item.metadata.get("source_type") == "graph" for item in results)
