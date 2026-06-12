from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


class Settings:
    app_name: str = "Enterprise RAG Agent Knowledge Assistant"
    root_dir: Path = ROOT_DIR
    data_dir: Path = ROOT_DIR / "data"
    raw_dir: Path = data_dir / "raw"
    processed_dir: Path = data_dir / "processed"
    vector_dir: Path = data_dir / "vector_store"
    eval_dir: Path = data_dir / "eval"
    logs_dir: Path = ROOT_DIR / "logs"

    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")

    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_base_url: str = os.getenv(
        "OPENAI_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )
    llm_model: str = os.getenv("LLM_MODEL", "qwen-plus")
    llm_api_type: str = os.getenv("LLM_API_TYPE", "chat_completions")
    disable_remote_llm: bool = _bool("DISABLE_REMOTE_LLM", True)
    llm_fallback_enabled: bool = _bool("LLM_FALLBACK_ENABLED", False)
    llm_timeout_seconds: int = _int("LLM_TIMEOUT_SECONDS", 30)

    embedding_provider: str = os.getenv("EMBEDDING_PROVIDER", "local")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "")
    embedding_dim: int = _int("EMBEDDING_DIM", 384)
    embedding_batch_size: int = _int("EMBEDDING_BATCH_SIZE", 10)
    embedding_send_dimensions: bool = _bool("EMBEDDING_SEND_DIMENSIONS", True)

    vector_backend: str = os.getenv("VECTOR_BACKEND", "local")
    milvus_host: str = os.getenv("MILVUS_HOST", "127.0.0.1")
    milvus_port: str = os.getenv("MILVUS_PORT", "19530")
    milvus_user: str = os.getenv("MILVUS_USER", "")
    milvus_password: str = os.getenv("MILVUS_PASSWORD", "")
    milvus_secure: bool = _bool("MILVUS_SECURE", False)
    milvus_collection: str = os.getenv("MILVUS_COLLECTION", "enterprise_rag_chunks")
    milvus_index_type: str = os.getenv("MILVUS_INDEX_TYPE", "IVF_FLAT")
    search_strategy: str = os.getenv("SEARCH_STRATEGY", "hybrid_rerank")
    top_k: int = _int("TOP_K", 5)
    bm25_weight: float = _float("BM25_WEIGHT", 0.4)
    vector_weight: float = _float("VECTOR_WEIGHT", 0.6)
    min_retrieval_score: float = _float("MIN_RETRIEVAL_SCORE", 0.18)

    enable_graphrag: bool = _bool("ENABLE_GRAPHRAG", False)
    neo4j_uri: str = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    neo4j_user: str = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password: str = os.getenv("NEO4J_PASSWORD", "password")
    neo4j_database: str = os.getenv("NEO4J_DATABASE", "neo4j")

    graph_extractor_provider: str = os.getenv("GRAPH_EXTRACTOR_PROVIDER", "llm")
    graph_max_triples_per_chunk: int = _int("GRAPH_MAX_TRIPLES_PER_CHUNK", 8)
    graph_entity_min_len: int = _int("GRAPH_ENTITY_MIN_LEN", 2)
    graph_relation_confidence_threshold: float = _float("GRAPH_RELATION_CONFIDENCE_THRESHOLD", 0.5)

    enable_graph_community: bool = _bool("ENABLE_GRAPH_COMMUNITY", True)
    graph_community_algo: str = os.getenv("GRAPH_COMMUNITY_ALGO", "leiden")
    graph_community_fallback: str = os.getenv("GRAPH_COMMUNITY_FALLBACK", "connected_components")
    graph_summary_max_chunks: int = _int("GRAPH_SUMMARY_MAX_CHUNKS", 20)

    graph_local_depth: int = _int("GRAPH_LOCAL_DEPTH", 2)
    graph_local_top_k: int = _int("GRAPH_LOCAL_TOP_K", 10)
    graph_global_top_k: int = _int("GRAPH_GLOBAL_TOP_K", 5)
    graph_rrf_weight_vector: float = _float("GRAPH_RRF_WEIGHT_VECTOR", 0.45)
    graph_rrf_weight_bm25: float = _float("GRAPH_RRF_WEIGHT_BM25", 0.30)
    graph_rrf_weight_graph: float = _float("GRAPH_RRF_WEIGHT_GRAPH", 0.25)

    chunk_size: int = _int("CHUNK_SIZE", 800)
    chunk_overlap: int = _int("CHUNK_OVERLAP", 120)
    short_memory_turns: int = _int("SHORT_MEMORY_TURNS", 6)

    def ensure_dirs(self) -> None:
        for path in [
            self.data_dir,
            self.raw_dir,
            self.processed_dir,
            self.vector_dir,
            self.eval_dir,
            self.logs_dir,
        ]:
            path.mkdir(parents=True, exist_ok=True)

    @property
    def sqlite_path(self) -> Path:
        if not self.database_url.startswith("sqlite:///"):
            raise ValueError("Only sqlite:/// DATABASE_URL is supported in the local demo")
        raw_path = self.database_url.replace("sqlite:///", "", 1)
        path = Path(raw_path)
        if not path.is_absolute():
            path = self.root_dir / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
settings.ensure_dirs()
