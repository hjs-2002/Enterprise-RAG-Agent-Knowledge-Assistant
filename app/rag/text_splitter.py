from __future__ import annotations

import re

from app.rag.schemas import Chunk, Document


class TextSplitter:
    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 120):
        if chunk_size < 50:
            raise ValueError("chunk_size must be at least 50 characters")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def _units(self, text: str) -> list[str]:
        cleaned = re.sub(r"\r\n?", "\n", text.strip())
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
        units: list[str] = []
        for paragraph in paragraphs or [cleaned]:
            sentence_parts = re.split(r"(?<=[。！？.!?；;])\s+|\n+", paragraph)
            units.extend([part.strip() for part in sentence_parts if part.strip()])
        return units

    def _hard_split(self, text: str) -> list[str]:
        parts: list[str] = []
        start = 0
        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            parts.append(text[start:end].strip())
            if end >= len(text):
                break
            start = max(0, end - self.chunk_overlap)
        return [part for part in parts if part]

    def split_text(self, text: str) -> list[str]:
        units = self._units(text)
        chunks: list[str] = []
        current = ""
        for unit in units:
            if len(unit) > self.chunk_size:
                if current.strip():
                    chunks.append(current.strip())
                    current = ""
                chunks.extend(self._hard_split(unit))
                continue

            candidate = f"{current}\n{unit}".strip() if current else unit
            if len(candidate) <= self.chunk_size:
                current = candidate
            else:
                chunks.append(current.strip())
                overlap = current[-self.chunk_overlap :].strip() if self.chunk_overlap else ""
                current = f"{overlap}\n{unit}".strip() if overlap else unit

        if current.strip():
            chunks.append(current.strip())
        return chunks

    def split_documents(self, documents: list[Document]) -> list[Chunk]:
        chunks: list[Chunk] = []
        for doc in documents:
            for index, text in enumerate(self.split_text(doc.text)):
                metadata = dict(doc.metadata)
                metadata.update(
                    {
                        "document_id": doc.id,
                        "chunk_index": index,
                        "source": doc.source,
                    }
                )
                chunks.append(
                    Chunk(
                        id=f"{doc.id}:{index}",
                        document_id=doc.id,
                        chunk_index=index,
                        text=text,
                        source=doc.source,
                        file_name=doc.file_name,
                        file_type=doc.file_type,
                        page=doc.page,
                        created_at=doc.created_at,
                        metadata=metadata,
                    )
                )
        return chunks
