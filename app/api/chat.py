from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.agent.executor import AgentExecutor
from app.api.conversations import create_conversation, ensure_conversation_access
from app.auth.service import optional_user
from app.memory.short_term import add_message, get_recent_messages
from app.rag.pipeline import RAGPipeline, maybe_save_conversation_summary


router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    conversation_id: str | None = None
    mode: str = "rag"
    search_strategy: str | None = None


@router.post("/chat")
def chat(payload: ChatRequest, request: Request) -> dict:
    user = optional_user(request)
    user_id = user.id if user else None
    if payload.conversation_id:
        ensure_conversation_access(payload.conversation_id, user_id)
        conversation_id = payload.conversation_id
    else:
        conversation = create_conversation(user_id, payload.message[:40] or "Guest conversation")
        conversation_id = conversation["id"]

    add_message(conversation_id, user_id, "user", payload.message)

    if payload.mode == "agent":
        result = AgentExecutor().run(
            payload.message,
            user_id=user_id,
            conversation_id=conversation_id,
            search_strategy=payload.search_strategy,
        )
        answer = result["final_answer"]
        response = {
            "conversation_id": conversation_id,
            "answer": answer,
            "sources": result.get("sources", []),
            "answer_status": result["answer_status"],
            "retrieval_confidence": result.get("retrieval_confidence", 0.0),
            "latency_ms": result.get("latency_ms", 0),
            "tool_calls": result.get("tool_calls", []),
            "reflection": result.get("reflection", {}),
        }
    else:
        result = RAGPipeline().answer(
            payload.message,
            user_id=user_id,
            conversation_id=conversation_id,
            search_strategy=payload.search_strategy,
        )
        answer = result["answer"]
        response = {"conversation_id": conversation_id, **result, "tool_calls": [], "reflection": {}}

    add_message(
        conversation_id,
        user_id,
        "assistant",
        answer,
        answer_status=response["answer_status"],
        metadata=response,
    )
    recent = get_recent_messages(conversation_id, user_id)
    maybe_save_conversation_summary(user_id, conversation_id, recent, response["answer_status"])
    return response
