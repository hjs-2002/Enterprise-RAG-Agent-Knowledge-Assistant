from __future__ import annotations

import json
from uuid import uuid4

from app.config import settings
from app.database import get_connection
from app.rag.schemas import utc_now


def get_recent_messages(
    conversation_id: str | None,
    user_id: str | None,
    turns: int | None = None,
) -> list[dict]:
    if not conversation_id:
        return []
    limit = (turns or settings.short_memory_turns) * 2
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT role, content, created_at
            FROM messages
            WHERE conversation_id = ? AND (user_id IS ? OR user_id = ?)
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (conversation_id, user_id, user_id, limit),
        ).fetchall()
    return [
        {"role": row["role"], "content": row["content"], "created_at": row["created_at"]}
        for row in reversed(rows)
    ]


def add_message(
    conversation_id: str,
    user_id: str | None,
    role: str,
    content: str,
    answer_status: str | None = None,
    metadata: dict | None = None,
) -> str:
    message_id = str(uuid4())
    now = utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO messages
                (id, conversation_id, user_id, role, content, answer_status, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                conversation_id,
                user_id,
                role,
                content,
                answer_status,
                json.dumps(metadata or {}, ensure_ascii=False),
                now,
            ),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND (user_id IS ? OR user_id = ?)",
            (now, conversation_id, user_id, user_id),
        )
    return message_id
