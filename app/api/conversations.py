from __future__ import annotations

import json
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from app.auth.service import require_user
from app.database import get_connection
from app.rag.schemas import utc_now


router = APIRouter(prefix="/conversations", tags=["conversations"])


class ConversationCreate(BaseModel):
    title: str = "New conversation"


def create_conversation(user_id: str | None, title: str) -> dict:
    conversation_id = str(uuid4())
    now = utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO conversations (id, user_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (conversation_id, user_id, title[:120] or "New conversation", now, now),
        )
    return {
        "id": conversation_id,
        "user_id": user_id,
        "title": title[:120] or "New conversation",
        "created_at": now,
        "updated_at": now,
    }


def ensure_conversation_access(conversation_id: str, user_id: str | None) -> dict:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM conversations
            WHERE id = ? AND (user_id IS ? OR user_id = ?)
            """,
            (conversation_id, user_id, user_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return dict(row)


@router.get("")
def list_conversations(request: Request) -> list[dict]:
    user = require_user(request)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM conversations
            WHERE user_id = ?
            ORDER BY updated_at DESC
            """,
            (user.id,),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("")
def post_conversation(payload: ConversationCreate, request: Request) -> dict:
    user = require_user(request)
    return create_conversation(user.id, payload.title)


@router.get("/{conversation_id}/messages")
def list_messages(conversation_id: str, request: Request) -> list[dict]:
    user = require_user(request)
    ensure_conversation_access(conversation_id, user.id)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT *
            FROM messages
            WHERE conversation_id = ? AND user_id = ?
            ORDER BY created_at ASC
            """,
            (conversation_id, user.id),
        ).fetchall()
    return [
        {
            **dict(row),
            "metadata": json.loads(row["metadata_json"] or "{}"),
        }
        for row in rows
    ]
