from dataclasses import dataclass
from typing import Protocol

from app.models.knowledge import KnowledgeChunk


class RagUnavailable(RuntimeError):
    pass


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class VectorPoint:
    chunk_id: int
    hospital_id: int
    vector: list[float]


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
    ) -> None:
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.minimum_score = minimum_score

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
            vectors = self.embedding_provider.embed(
                [chunk.content for chunk in eligible_chunks] + [query]
            )
            self.vector_store.upsert(
                [
                    VectorPoint(chunk.id, chunk.hospital_id, vector)
                    for chunk, vector in zip(eligible_chunks, vectors[:-1], strict=True)
                ]
            )
            matches = self.vector_store.search(
                vectors[-1], hospital_id=hospital_id, limit=limit
            )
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
