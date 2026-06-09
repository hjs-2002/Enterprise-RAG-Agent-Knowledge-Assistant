from __future__ import annotations

import json
from uuid import uuid4

from app.database import get_connection
from app.rag.bm25_store import bm25_tokenize
from app.rag.schemas import utc_now


def add_memory(
    user_id: str,
    content: str,
    source: str = "manual",
    metadata: dict | None = None,
) -> dict:
    memory_id = str(uuid4())
    now = utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO memories (id, user_id, content, source, created_at, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                memory_id,
                user_id,
                content,
                source,
                now,
                json.dumps(metadata or {}, ensure_ascii=False),
            ),
        )
    return {
        "id": memory_id,
        "user_id": user_id,
        "content": content,
        "source": source,
        "created_at": now,
        "metadata": metadata or {},
    }


def list_user_memories(user_id: str) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM memories
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [_row_to_memory(row) for row in rows]


def delete_memory(user_id: str, memory_id: str) -> bool:
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM memories WHERE id = ? AND user_id = ?",
            (memory_id, user_id),
        )
        return cursor.rowcount > 0


def search_memories(user_id: str | None, query: str, limit: int = 5) -> list[dict]:
    if not user_id:
        return []
    memories = list_user_memories(user_id)
    query_terms = set(bm25_tokenize(query))
    if not query_terms:
        return memories[:limit]
    scored = []
    for memory in memories:
        terms = set(bm25_tokenize(memory["content"]))
        score = len(query_terms & terms) / max(1, len(query_terms))
        if score > 0:
            item = dict(memory)
            item["score"] = score
            scored.append(item)
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:limit]


def _row_to_memory(row) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "content": row["content"],
        "source": row["source"],
        "created_at": row["created_at"],
        "metadata": json.loads(row["metadata_json"] or "{}"),
    }
