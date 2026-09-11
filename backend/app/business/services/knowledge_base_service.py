"""Hospital-scoped knowledge document ingestion."""
from __future__ import annotations

from datetime import UTC, date, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import api_error
from app.business.models.hospital import Hospital, HospitalDepartment
from app.business.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeStatus
from app.business.models.user import User, UserRole
from app.core.knowledge_chunking import split_knowledge_text

MAX_FILE_BYTES = 10 * 1024 * 1024
SUPPORTED_SUFFIXES = {".pdf", ".doc", ".docx", ".txt", ".md"}


class KnowledgeBaseService:
    def __init__(self, db: Session, rag=None) -> None:
        self.db = db
        self.rag = rag

    def assert_access(self, user: User, hospital_id: int) -> None:
        if user.role == UserRole.PLATFORM_ADMIN: return
        if user.role != UserRole.HOSPITAL_ADMIN or user.hospital_id != hospital_id:
            raise api_error(403, "HOSPITAL_KNOWLEDGE_FORBIDDEN", "无权管理该医院知识库")

    def list_documents(self, hospital_id: int) -> list[KnowledgeDocument]:
        return list(self.db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.hospital_id == hospital_id).order_by(KnowledgeDocument.created_at.desc())))

    def upload(self, *, hospital_id: int, user: User, files: list[tuple[str, bytes]], department_id: int | None,
               document_type: str, version: str | None, source_url: str, source_published_at: datetime,
               verified_at: datetime, expires_at: date | None = None) -> list[KnowledgeDocument]:
        if self.db.get(Hospital, hospital_id) is None: raise api_error(404, "HOSPITAL_NOT_FOUND", "医院不存在")
        if department_id is not None and self.db.scalar(select(HospitalDepartment.id).where(HospitalDepartment.id == department_id, HospitalDepartment.hospital_id == hospital_id)) is None:
            raise api_error(422, "DEPARTMENT_NOT_IN_HOSPITAL", "科室不属于该医院")
        if not source_url.startswith(("https://", "http://")):
            raise api_error(422, "KNOWLEDGE_SOURCE_REQUIRED", "知识资料必须提供可核验的官方来源 URL")
        if verified_at > datetime.now(UTC):
            raise api_error(422, "KNOWLEDGE_VERIFICATION_INVALID", "核验日期不能晚于当前时间")
        documents: list[KnowledgeDocument] = []
        for filename, raw in files:
            suffix = Path(filename).suffix.lower()
            if suffix not in SUPPORTED_SUFFIXES: raise api_error(422, "UNSUPPORTED_KNOWLEDGE_FILE", "仅支持 PDF、Word、TXT、Markdown 文件")
            if not raw or len(raw) > MAX_FILE_BYTES: raise api_error(422, "INVALID_KNOWLEDGE_FILE", "知识库文件不能为空且不得超过 10MB")
            text = self._extract(filename, raw)
            if not text.strip(): raise api_error(422, "EMPTY_KNOWLEDGE_FILE", f"{filename} 未提取到可用文本")
            doc = KnowledgeDocument(
                hospital_id=hospital_id, department_id=department_id, document_type=document_type,
                title=Path(filename).stem[:200], version=version or datetime.now(UTC).strftime("%Y%m%d%H%M%S") + uuid4().hex[:6],
                status=KnowledgeStatus.ACTIVE, effective_date=date.today(), expires_at=expires_at,
                source_url=source_url, source_published_at=source_published_at, verified_at=verified_at,
                reviewed_by_id=user.id, source_filename=filename[:255], uploaded_by_id=user.id,
            )
            self.db.add(doc); self.db.flush()
            for index, draft in enumerate(split_knowledge_text(text)):
                digest = sha256(draft.content.encode()).hexdigest()
                self.db.add(KnowledgeChunk(
                    hospital_id=hospital_id, document_id=doc.id, department_id=department_id, chunk_index=index,
                    section=draft.section, parent_section=draft.parent_section, content=draft.content,
                    embedding_text=draft.embedding_text, content_hash=digest, vector_id=f"upload-{doc.id}-{digest[:20]}",
                    metadata_json={"hospital_id": hospital_id, "document_id": doc.id, "department_id": department_id,
                                   "source_filename": filename, "source_url": source_url, "verified_at": verified_at.isoformat()},
                ))
            documents.append(doc)
        self.db.commit()
        if self.rag is not None and self.rag.available:
            for document in documents:
                chunks = list(self.db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id)))
                self.rag.index(chunks)
        for doc in documents: self.db.refresh(doc)
        return documents

    def delete(self, hospital_id: int, document_id: int) -> None:
        document = self.db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.id == document_id, KnowledgeDocument.hospital_id == hospital_id))
        if document is None: raise api_error(404, "KNOWLEDGE_DOCUMENT_NOT_FOUND", "知识库文档不存在")
        self.db.delete(document); self.db.commit()

    @staticmethod
    def _extract(filename: str, raw: bytes) -> str:
        suffix = Path(filename).suffix.lower()
        if suffix == ".pdf": return "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(raw)).pages)
        if suffix == ".docx":
            try:
                from docx import Document
            except ImportError as exc:
                raise api_error(503, "WORD_PARSER_UNAVAILABLE", "Word 文档解析组件未安装") from exc
            return "\n".join(paragraph.text for paragraph in Document(BytesIO(raw)).paragraphs)
        if suffix == ".doc": raise api_error(422, "LEGACY_WORD_NOT_SUPPORTED", "DOC 请先转换为 DOCX 后上传")
        return raw.decode("utf-8", errors="ignore")
