from app.rag.bm25_store import BM25Store
from app.rag.embeddings import HashingEmbeddingProvider
from app.rag.retriever import Retriever
from app.rag.schemas import Document
from app.rag.text_splitter import TextSplitter
from app.rag.vector_store import LocalVectorStore


def _retriever(tmp_path):
    docs = [
        Document(
            text="VPN access requires multi-factor authentication for remote work.",
            source="security.md",
            file_name="security.md",
            file_type="md",
        ),
        Document(
            text="Core databases are backed up every six hours. RTO is four hours.",
            source="ops.md",
            file_name="ops.md",
            file_type="md",
        ),
    ]
    chunks = TextSplitter(chunk_size=100, chunk_overlap=10).split_documents(docs)
    embedder = HashingEmbeddingProvider(dim=384)
    vectors = embedder.embed_texts([chunk.text for chunk in chunks])
    vector_store = LocalVectorStore(tmp_path)
    vector_store.add_documents(chunks, vectors)
    bm25 = BM25Store(tmp_path)
    bm25.build(chunks)
    return Retriever(vector_store=vector_store, bm25_store=bm25, embedding_provider=embedder)


def test_retrieval_strategies_return_results(tmp_path):
    retriever = _retriever(tmp_path)

    for strategy in ["semantic", "bm25", "hybrid"]:
        results = retriever.search("How often are databases backed up?", strategy=strategy, top_k=2)
        assert results
        assert results[0].file_name in {"ops.md", "security.md"}
