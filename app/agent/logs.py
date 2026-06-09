from __future__ import annotations

import json
from uuid import uuid4

from app.database import get_connection
from app.rag.schemas import utc_now


def record_tool_call(
    user_id: str | None,
    conversation_id: str | None,
    tool_name: str,
    tool_input,
    tool_output,
    status: str,
    latency_ms: int,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO agent_logs
                (id, user_id, conversation_id, tool_name, tool_input, tool_output,
                 status, latency_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                user_id,
                conversation_id,
                tool_name,
                json.dumps(tool_input, ensure_ascii=False),
                json.dumps(tool_output, ensure_ascii=False),
                status,
                latency_ms,
                utc_now(),
            ),
        )
