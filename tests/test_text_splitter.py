from app.rag.schemas import Document
from app.rag.text_splitter import TextSplitter


def test_text_splitter_respects_chunk_size_and_overlap():
    text = (
        "第一段介绍企业制度，包含请假、报销和远程办公。\n\n"
        "第二段介绍系统运维，包含备份、告警和回滚。" * 8
    )
    splitter = TextSplitter(chunk_size=120, chunk_overlap=20)
    chunks = splitter.split_documents(
        [Document(text=text, source="demo.md", file_name="demo.md", file_type="md")]
    )

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 140 for chunk in chunks)
    assert chunks[0].id.endswith(":0")
    assert chunks[0].metadata["source"] == "demo.md"


def test_text_splitter_preserves_metadata():
    doc = Document(
        text="A paragraph about RAG.\n\nAnother paragraph about Agent tools.",
        source="handbook.md",
        file_name="handbook.md",
        file_type="md",
        metadata={"department": "ai"},
    )
    chunks = TextSplitter(chunk_size=80, chunk_overlap=10).split_documents([doc])

    assert chunks[0].document_id == doc.id
    assert chunks[0].metadata["department"] == "ai"
