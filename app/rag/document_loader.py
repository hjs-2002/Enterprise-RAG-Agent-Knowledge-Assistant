from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable
from uuid import uuid5, NAMESPACE_URL

from app.rag.schemas import Document, utc_now


SUPPORTED_SUFFIXES = {".txt", ".md", ".csv", ".json", ".pdf", ".docx"}


def _document_id(path: Path, page: int | None = None, id_hint: str = "") -> str:
    stat = path.stat()
    raw = f"{path.resolve()}::{page or 0}::{id_hint}::{stat.st_mtime_ns}"
    return str(uuid5(NAMESPACE_URL, raw))


def _base_document(
    path: Path,
    text: str,
    page: int | None = None,
    id_hint: str = "",
    **metadata,
) -> Document:
    return Document(
        id=_document_id(path, page, id_hint),
        text=text.strip(),
        source=str(path),
        file_name=path.name,
        file_type=path.suffix.lower().lstrip("."),
        page=page,
        created_at=utc_now(),
        metadata=metadata,
    )


def _load_text(path: Path) -> list[Document]:
    return [_base_document(path, path.read_text(encoding="utf-8", errors="ignore"))]


def _load_csv(path: Path) -> list[Document]:
    documents: list[Document] = []
    with path.open("r", encoding="utf-8-sig", errors="ignore", newline="") as f:
        raw_rows = list(csv.reader(f))
        if not raw_rows:
            return [_base_document(path, "", row_count=0)]
        header = [cell.strip() for cell in raw_rows[0]]
        has_header = bool(header) and all(header) and any(
            any(ch.isalpha() for ch in cell) for cell in header
        )
        if has_header:
            for i, row in enumerate(raw_rows[1:], start=1):
                record = {key: value.strip() for key, value in zip(header, row)}
                question = record.get("question", "")
                answer = record.get("answer", "")
                owner = record.get("owner", "")
                if question or answer:
                    text = "\n".join(
                        part
                        for part in [
                            f"问题：{question}" if question else "",
                            f"答案：{answer}" if answer else "",
                            f"负责人：{owner}" if owner else "",
                        ]
                        if part
                    )
                else:
                    values = [
                        f"{key}：{value}"
                        for key, value in record.items()
                        if value not in {None, ""}
                    ]
                    text = "\n".join(values)
                documents.append(
                    _base_document(
                        path,
                        text,
                        id_hint=f"row-{i}",
                        row_number=i,
                        question=question,
                        answer=answer,
                        owner=owner,
                    )
                )
        else:
            for i, row in enumerate(raw_rows, start=1):
                documents.append(
                    _base_document(
                        path,
                        "；".join(cell.strip() for cell in row if cell.strip()),
                        id_hint=f"row-{i}",
                        row_number=i,
                    )
                )
    return documents


def _flatten_json(obj, prefix: str = "") -> Iterable[str]:
    if isinstance(obj, dict):
        for key, value in obj.items():
            next_prefix = f"{prefix}.{key}" if prefix else str(key)
            yield from _flatten_json(value, next_prefix)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from _flatten_json(value, f"{prefix}[{i}]")
    else:
        yield f"{prefix}: {obj}"


def _load_json(path: Path) -> list[Document]:
    data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    if isinstance(data, list):
        lines = []
        for i, item in enumerate(data, start=1):
            flattened = "; ".join(_flatten_json(item))
            lines.append(f"Item {i}: {flattened}")
    else:
        lines = list(_flatten_json(data))
    return [_base_document(path, "\n".join(lines), json_type=type(data).__name__)]


def _load_pdf(path: Path) -> list[Document]:
    try:
        from PyPDF2 import PdfReader
    except Exception as exc:  # pragma: no cover - dependency is optional at runtime
        raise RuntimeError("PDF parsing requires PyPDF2") from exc

    reader = PdfReader(str(path))
    documents: list[Document] = []
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            documents.append(_base_document(path, text, page=index, total_pages=len(reader.pages)))
    return documents


def _load_docx(path: Path) -> list[Document]:
    try:
        import docx
    except Exception as exc:  # pragma: no cover - dependency is optional at runtime
        raise RuntimeError("DOCX parsing requires python-docx") from exc

    document = docx.Document(str(path))
    paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    return [_base_document(path, "\n".join(paragraphs), paragraph_count=len(paragraphs))]


def load_document(path: str | Path) -> list[Document]:
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type: {suffix}")
    if suffix in {".txt", ".md"}:
        return _load_text(file_path)
    if suffix == ".csv":
        return _load_csv(file_path)
    if suffix == ".json":
        return _load_json(file_path)
    if suffix == ".pdf":
        return _load_pdf(file_path)
    if suffix == ".docx":
        return _load_docx(file_path)
    raise ValueError(f"Unsupported file type: {suffix}")


def load_documents_from_directory(directory: str | Path) -> list[Document]:
    root = Path(directory)
    documents: list[Document] = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
            documents.extend(load_document(path))
    return [doc for doc in documents if doc.text.strip()]
