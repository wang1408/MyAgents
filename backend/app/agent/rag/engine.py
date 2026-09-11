from dataclasses import dataclass
from typing import Protocol

from app.business.models.knowledge import KnowledgeChunk


class RagUnavailable(RuntimeError):
    pass


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class VectorPoint:
    chunk_id: int
    hospital_id: int
    vector: list[float]
    payload: dict | None = None


@dataclass(frozen=True)
class VectorMatch:
    chunk_id: int
    hospital_id: int
    score: float


class VectorStore(Protocol):
    def upsert(self, points: list[VectorPoint]) -> None: ...

    def search(
        self, vector: list[float], *, hospital_id: int, limit: int
    ) -> list[VectorMatch]: ...


@dataclass(frozen=True)
class RagEvidence:
    chunk: KnowledgeChunk
    score: float


class HospitalRagEngine:
    def __init__(
        self,
        embedding_provider: EmbeddingProvider | None,
        vector_store: VectorStore | None,
        minimum_score: float = 0.15,
        *,
        allow_query_time_indexing: bool = False,
    ) -> None:
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.minimum_score = minimum_score
        self.allow_query_time_indexing = allow_query_time_indexing

    @property
    def available(self) -> bool:
        return self.embedding_provider is not None and self.vector_store is not None

    def retrieve(
        self,
        query: str,
        *,
        hospital_id: int,
        eligible_chunks: list[KnowledgeChunk],
        limit: int = 5,
    ) -> list[RagEvidence]:
        if not self.available or not eligible_chunks:
            return []
        assert self.embedding_provider is not None
        assert self.vector_store is not None
        try:
            if self.allow_query_time_indexing:
                # Compatibility for deterministic offline test data only. All
                # deployed environments index during knowledge publication.
                self.index(eligible_chunks)
            query_vector = self.embedding_provider.embed([query])[0]
            matches = self.vector_store.search(query_vector, hospital_id=hospital_id, limit=limit)
        except Exception:
            return []
        allowed = {
            chunk.id: chunk
            for chunk in eligible_chunks
            if chunk.hospital_id == hospital_id
        }
        return [
            RagEvidence(allowed[match.chunk_id], match.score)
            for match in matches
            if match.hospital_id == hospital_id
            and match.chunk_id in allowed
            and match.score >= self.minimum_score
        ]

    def index(self, chunks: list[KnowledgeChunk]) -> None:
        """Write vectors during indexing, never during normal retrieval."""
        if not self.available or not chunks:
            return
        assert self.embedding_provider is not None
        assert self.vector_store is not None
        vectors = self.embedding_provider.embed(
            [getattr(chunk, "embedding_text", None) or chunk.content for chunk in chunks]
        )
        self.vector_store.upsert(
            [
                VectorPoint(
                    chunk.id, chunk.hospital_id, vector,
                    {
                        "hospital_id": chunk.hospital_id,
                        "document_id": getattr(chunk, "document_id", None),
                        "department_id": getattr(chunk, "department_id", None),
                        "document_type": getattr(getattr(chunk, "document", None), "document_type", None),
                    },
                )
                for chunk, vector in zip(chunks, vectors, strict=True)
            ]
        )
