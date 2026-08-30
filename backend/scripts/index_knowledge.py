"""Upsert an approved local knowledge document and its section-level RAG chunks."""

from __future__ import annotations

import argparse
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
import re

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database import Database
from app.business.models.hospital import Hospital
from app.business.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeStatus
from app.agent.rag.bailian import BailianEmbeddingProvider
from app.agent.rag.engine import HospitalRagEngine
from app.agent.rag.qdrant import QdrantVectorStore


KNOWLEDGE_ROOT = Path(__file__).resolve().parents[1] / "data" / "import" / "knowledge"
CHUNK_SIZE = 900
CHUNK_OVERLAP = 120


def _metadata_value(text: str, key: str) -> str | None:
    """Read one explicit document metadata value from the local Markdown header."""
    prefix = f"- {key}："
    return next(
        (line.removeprefix(prefix).strip() for line in text.splitlines() if line.startswith(prefix)),
        None,
    )


def _parse_markdown(path: Path) -> tuple[dict[str, str], str]:
    """Read approved provenance metadata and body text from one source document."""
    text = path.read_text(encoding="utf-8")
    source_url = _metadata_value(text, "来源")
    if source_url is None:
        raise ValueError(f"Source URL missing from {path}")
    if "- 审核状态：approved" not in text:
        raise ValueError(f"Knowledge file is not approved for indexing: {path}")
    metadata = {
        "source_url": source_url,
        "document_type": _metadata_value(text, "文档类型") or "department_scope",
        "title": _metadata_value(text, "标题") or path.stem,
        "version": _metadata_value(text, "版本") or date.today().isoformat(),
        "effective_date": _metadata_value(text, "生效日期") or date.today().isoformat(),
    }
    return metadata, text


def _split_text(content: str) -> list[str]:
    """Split long source text with overlap so RAG keeps local context per chunk."""
    if len(content) <= CHUNK_SIZE:
        return [content]
    chunks: list[str] = []
    start = 0
    while start < len(content):
        end = min(start + CHUNK_SIZE, len(content))
        if end < len(content):
            boundary = content.rfind("。", start, end)
            if boundary > start + CHUNK_SIZE // 2:
                end = boundary + 1
        chunks.append(content[start:end].strip())
        if end == len(content):
            break
        start = end - CHUNK_OVERLAP
    return chunks


def _sections(content: str) -> list[tuple[str, str]]:
    """Keep each Markdown level-two heading as a separate database chunk section."""
    parts = re.split(r"^##\s+", content, flags=re.MULTILINE)
    sections: list[tuple[str, str]] = []
    for part in parts[1:]:
        title, _, body = part.partition("\n")
        body = body.strip()
        if body:
            sections.append((title.strip(), body))
    return sections or [("正文", content)]


def main() -> None:
    """Store one approved page as one document and one auditable initial chunk."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--hospital-code", required=True)
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--version")
    parser.add_argument("--effective-date")
    parser.add_argument("--document-type")
    parser.add_argument("--title", default=None)
    args = parser.parse_args()
    metadata, content = _parse_markdown(args.file)
    document_type = args.document_type or metadata["document_type"]
    version = args.version or metadata["version"]
    effective_date = args.effective_date or metadata["effective_date"]
    settings = get_settings()
    database = Database(settings)
    try:
        with database.session_factory() as session:
            hospital = session.scalar(select(Hospital).where(Hospital.code == args.hospital_code))
            if hospital is None:
                raise ValueError(f"Hospital not imported: {args.hospital_code}")
            title = args.title or metadata["title"]
            document = session.scalar(select(KnowledgeDocument).where(KnowledgeDocument.hospital_id == hospital.id, KnowledgeDocument.title == title, KnowledgeDocument.version == version))
            if document is None:
                document = KnowledgeDocument(hospital_id=hospital.id, document_type=document_type, title=title, version=version, effective_date=date.fromisoformat(effective_date), source_url=metadata["source_url"])
                session.add(document)
            document.document_type = document_type
            document.status = KnowledgeStatus.ACTIVE
            document.source_url = metadata["source_url"]
            document.source_published_at = datetime.now().astimezone()
            document.effective_date = date.fromisoformat(effective_date)
            session.flush()
            chunk_specs = [
                (section, chunk_content)
                for section, section_content in _sections(content)
                for chunk_content in _split_text(section_content)
            ]
            current_hashes = {sha256(chunk_content.encode("utf-8")).hexdigest() for _, chunk_content in chunk_specs}
            session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id, KnowledgeChunk.content_hash.not_in(current_hashes)))
            for chunk_index, (section, chunk_content) in enumerate(chunk_specs):
                content_hash = sha256(chunk_content.encode("utf-8")).hexdigest()
                chunk = session.scalar(select(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id, KnowledgeChunk.content_hash == content_hash))
                if chunk is None:
                    chunk = KnowledgeChunk(hospital_id=hospital.id, document_id=document.id, department_id=None, chunk_index=chunk_index, section=section, content=chunk_content, content_hash=content_hash, vector_id=f"{hospital.code.lower()}-{content_hash[:20]}", metadata_json={})
                    session.add(chunk)
                    session.flush()
                chunk.chunk_index = chunk_index
                chunk.section = section
                chunk.metadata_json = {"hospital_id": hospital.id, "document_id": document.id, "chunk_id": chunk.id, "department_id": None, "document_type": document.document_type, "title": document.title, "section": chunk.section, "version": document.version, "source_url": metadata["source_url"], "content_hash": content_hash}
            session.commit()
            # Indexing is deliberately a publish-time concern. Online RAG
            # requests only search Qdrant and never mutate it.
            if settings.qdrant_url and settings.bailian_api_key and settings.bailian_base_url:
                chunks = list(session.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id)))
                HospitalRagEngine(
                    BailianEmbeddingProvider(settings),
                    QdrantVectorStore(
                        settings.qdrant_url, settings.qdrant_collection,
                        settings.qdrant_api_key, settings.rag_request_timeout_seconds,
                    ),
                ).index(chunks)
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
