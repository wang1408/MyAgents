"""Hybrid retrieval that stays portable across MySQL production and SQLite tests."""

from __future__ import annotations

from collections import defaultdict
import math
import re

from app.agent.decision.core import DecisionTask, RetrievalResult
from app.agent.rag.engine import HospitalRagEngine, RagEvidence


RRF_K = 60
RETRIEVAL_LIMIT = 40


def tokenize(text: str) -> list[str]:
    normalized = text.lower()
    latin = re.findall(r"[a-z0-9.+-]{2,}", normalized)
    han = "".join(re.findall(r"[\u4e00-\u9fff]", normalized))
    bigrams = [han[index:index + 2] for index in range(max(0, len(han) - 1))]
    return latin + bigrams


class HybridHospitalRetriever:
    def __init__(self, rag: HospitalRagEngine, knowledge) -> None:
        self.rag = rag
        self.knowledge = knowledge

    def retrieve_task(self, task: DecisionTask) -> RetrievalResult:
        chunks = self.knowledge.eligible_chunks(task.hospital_id, document_types={"department_scope"})
        # Lexical retrieval remains available during an embedding/vector
        # outage. This is a degraded but useful path; it is still hard-scoped
        # to the selected hospital and its eligible documents.
        dense = (
            self.rag.retrieve(task.query, hospital_id=task.hospital_id, eligible_chunks=chunks, limit=RETRIEVAL_LIMIT)
            if self.rag.available
            else []
        )
        lexical = self._lexical(task.query, chunks)[:RETRIEVAL_LIMIT]
        fused = self._fuse(dense, lexical)
        source = "hybrid_rrf" if dense else "lexical_fallback"
        return RetrievalResult(tuple(fused), source, tuple(sorted(task.key_terms)), unavailable=not bool(fused))

    @staticmethod
    def _lexical(query: str, chunks: list) -> list[RagEvidence]:
        query_terms = tokenize(query)
        if not query_terms or not chunks:
            return []
        documents = [tokenize(f"{getattr(chunk, 'embedding_text', None) or chunk.content}") for chunk in chunks]
        df: defaultdict[str, int] = defaultdict(int)
        for tokens in documents:
            for term in set(tokens):
                df[term] += 1
        average = sum(len(tokens) for tokens in documents) / max(1, len(documents))
        scored: list[tuple[float, object]] = []
        for chunk, tokens in zip(chunks, documents, strict=True):
            counts: defaultdict[str, int] = defaultdict(int)
            for token in tokens:
                counts[token] += 1
            score = 0.0
            for term in set(query_terms):
                if not counts[term]:
                    continue
                idf = math.log(1 + (len(documents) - df[term] + 0.5) / (df[term] + 0.5))
                score += idf * counts[term] * 2.2 / (counts[term] + 1.2 * (0.25 + 0.75 * len(tokens) / max(1, average)))
            if score:
                scored.append((score, chunk))
        return [RagEvidence(chunk, score) for score, chunk in sorted(scored, key=lambda item: item[0], reverse=True)]

    @staticmethod
    def _fuse(dense: list[RagEvidence], lexical: list[RagEvidence]) -> list[RagEvidence]:
        scores: defaultdict[int, float] = defaultdict(float)
        chunks = {}
        for ranked in (dense, lexical):
            for rank, item in enumerate(ranked, 1):
                scores[item.chunk.id] += 1 / (RRF_K + rank)
                chunks[item.chunk.id] = item.chunk
        selected: list[RagEvidence] = []
        parent_sections: set[str] = set()
        for chunk_id, score in sorted(scores.items(), key=lambda item: item[1], reverse=True):
            chunk = chunks[chunk_id]
            parent = getattr(chunk, "parent_section", None) or chunk.section
            if parent in parent_sections:
                continue
            parent_sections.add(parent)
            selected.append(RagEvidence(chunk, score))
            if len(selected) == 10:
                break
        return selected
