import math
from collections import Counter
from hashlib import sha256

from app.agents.shared.rag.engine import VectorMatch, VectorPoint


class HashEmbeddingProvider:
    """Deterministic local embedding for tests and offline demos, not production NLP."""

    def __init__(self, dimension: int = 256) -> None:
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimension
            normalized = "".join(text.lower().split())
            # Character unigrams keep short Chinese symptom phrases retrievable;
            # bigrams retain enough local order to avoid a pure bag-of-characters.
            tokens = list(normalized)
            tokens.extend(
                normalized[index : index + 2]
                for index in range(max(0, len(normalized) - 1))
            )
            for token, count in Counter(tokens).items():
                # Python's hash is salted per process; stable hashing keeps offline
                # demos and evaluation thresholds reproducible across restarts.
                index = int.from_bytes(sha256(token.encode("utf-8")).digest()[:8])
                vector[index % self.dimension] += float(count)
            magnitude = math.sqrt(sum(value * value for value in vector)) or 1.0
            vectors.append([value / magnitude for value in vector])
        return vectors


class InMemoryVectorStore:
    def __init__(self) -> None:
        self.points: dict[int, VectorPoint] = {}

    def upsert(self, points: list[VectorPoint]) -> None:
        for point in points:
            self.points[point.chunk_id] = point

    def search(
        self, vector: list[float], *, hospital_id: int, limit: int
    ) -> list[VectorMatch]:
        matches = [
            VectorMatch(
                point.chunk_id,
                point.hospital_id,
                sum(a * b for a, b in zip(vector, point.vector, strict=True)),
            )
            for point in self.points.values()
            if point.hospital_id == hospital_id
        ]
        return sorted(matches, key=lambda item: item.score, reverse=True)[:limit]
