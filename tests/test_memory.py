from uuid import uuid4

from app.database import init_db
from app.memory.long_term import add_memory, list_user_memories, search_memories


def test_long_term_memory_is_user_isolated():
    init_db()
    user_a = f"user-a-{uuid4()}"
    user_b = f"user-b-{uuid4()}"
    add_memory(user_a, "User A prefers RAG evaluation with MRR.", source="manual")
    add_memory(user_b, "User B works on payroll policy.", source="manual")

    memories_a = list_user_memories(user_a)
    memories_b = list_user_memories(user_b)

    assert all(memory["user_id"] == user_a for memory in memories_a)
    assert all(memory["user_id"] == user_b for memory in memories_b)
    assert search_memories(user_a, "MRR")
    assert not search_memories(user_a, "payroll")
