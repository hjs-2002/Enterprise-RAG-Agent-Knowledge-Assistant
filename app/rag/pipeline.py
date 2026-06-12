from __future__ import annotations

import json
import time
from pathlib import Path

from app.config import settings
from app.llm.client import OpenAICompatibleLLM
from app.memory.long_term import add_memory, search_memories
from app.memory.short_term import get_recent_messages
from app.memory.summarizer import summarize_messages
from app.rag.bm25_store import BM25Store
from app.rag.document_loader import load_documents_from_directory
from app.rag.embeddings import get_embedding_provider
from app.rag.guardrail import assess_retrieval
from app.rag.prompt_builder import build_prompt_messages
from app.rag.retriever import Retriever
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import get_vector_store


class RAGPipeline:
    def __init__(self, retriever: Retriever | None = None, llm: OpenAICompatibleLLM | None = None):
        self.retriever = retriever or Retriever()
        self.llm = llm or OpenAICompatibleLLM()

    def answer(
        self,
        question: str,
        user_id: str | None = None,
        conversation_id: str | None = None,
        search_strategy: str | None = None,
    ) -> dict:
        started = time.perf_counter()
        short_memory = get_recent_messages(conversation_id, user_id)
        long_memory = search_memories(user_id, question)
        results = self.retriever.search(question, strategy=search_strategy, top_k=settings.top_k)
        decision = assess_retrieval(results)
        sources = [result.source_payload() for result in results[: settings.top_k]]

        if not decision.allowed:
            return {
                "answer": decision.message,
                "sources": sources,
                "answer_status": decision.answer_status,
                "retrieval_confidence": round(decision.retrieval_confidence, 4),
                "latency_ms": int((time.perf_counter() - started) * 1000),
            }

        prompt_messages = build_prompt_messages(question, results, short_memory, long_memory)
        llm_result = self.llm.chat(prompt_messages, contexts=results)
        if llm_result.status == "llm_error":
            answer_status = "llm_error"
            answer = f"LLM 调用失败，未生成回答。原因：{llm_result.error}"
        elif llm_result.status == "mock_answer":
            answer_status = "answered_offline"
            answer = llm_result.answer
        else:
            answer_status = "answered"
            answer = llm_result.answer

        return {
            "answer": answer,
            "sources": sources,
            "answer_status": answer_status,
            "retrieval_confidence": round(decision.retrieval_confidence, 4),
            "latency_ms": int((time.perf_counter() - started) * 1000),
        }


def maybe_save_conversation_summary(
    user_id: str | None,
    conversation_id: str | None,
    messages: list[dict],
    answer_status: str,
) -> None:
    if not user_id or not conversation_id:
        return
    if answer_status not in {"answered", "answered_offline"}:
        return
    summary, metadata = summarize_messages(messages)
    if not summary:
        return
    metadata["conversation_id"] = conversation_id
    add_memory(user_id, summary, source="conversation_summary", metadata=metadata)


def build_index(raw_dir: str | Path | None = None, clear: bool = True) -> dict:
    source_dir = Path(raw_dir or settings.raw_dir)
    documents = load_documents_from_directory(source_dir)
    splitter = TextSplitter(chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap)
    chunks = splitter.split_documents(documents)

    vector_store = get_vector_store()
    bm25_store = BM25Store()
    if clear:
        vector_store.clear()
        bm25_store.clear()

    provider = get_embedding_provider()
    if chunks:
        embeddings = provider.embed_texts([chunk.text for chunk in chunks])
        vector_store.add_documents(chunks, embeddings)
    vector_store.save()
    bm25_store.build(chunks)
    bm25_store.save()

    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    (settings.processed_dir / "chunks.json").write_text(
        json.dumps([chunk.model_dump() for chunk in chunks], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "documents": len(documents),
        "chunks": len(chunks),
        "vector_backend": settings.vector_backend,
        "embedding_provider": settings.embedding_provider,
        "index_dir": str(settings.vector_dir),
    }
