from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from app.auth.service import require_user
from app.memory.long_term import add_memory, delete_memory, list_user_memories


router = APIRouter(prefix="/memories", tags=["memories"])


class MemoryCreate(BaseModel):
    content: str


@router.get("")
def get_memories(request: Request) -> list[dict]:
    user = require_user(request)
    return list_user_memories(user.id)


@router.post("")
def post_memory(payload: MemoryCreate, request: Request) -> dict:
    user = require_user(request)
    return add_memory(user.id, payload.content, source="manual")


@router.delete("/{memory_id}")
def remove_memory(memory_id: str, request: Request) -> dict:
    user = require_user(request)
    if not delete_memory(user.id, memory_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")
    return {"ok": True}
