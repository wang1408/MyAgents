import httpx

from app.agents.shared.rag.engine import VectorMatch, VectorPoint


class QdrantVectorStore:
    def __init__(self, url: str, collection: str, api_key: str | None, timeout: float) -> None:
        self.url = url.rstrip("/")
        self.collection = collection
        self.api_key = api_key
        self.timeout = timeout

    @property
    def headers(self) -> dict[str, str]:
        return {"api-key": self.api_key} if self.api_key else {}

    def upsert(self, points: list[VectorPoint]) -> None:
        response = httpx.put(
            f"{self.url}/collections/{self.collection}/points",
            headers=self.headers,
            json={
                "points": [
                    {
                        "id": point.chunk_id,
                        "vector": point.vector,
                        "payload": {"hospital_id": point.hospital_id},
                    }
                    for point in points
                ]
            },
            timeout=self.timeout,
        )
        response.raise_for_status()

    def search(
        self, vector: list[float], *, hospital_id: int, limit: int
    ) -> list[VectorMatch]:
        response = httpx.post(
            f"{self.url}/collections/{self.collection}/points/search",
            headers=self.headers,
            json={
                "vector": vector,
                "limit": limit,
                "filter": {
                    "must": [
                        {"key": "hospital_id", "match": {"value": hospital_id}}
                    ]
                },
                "with_payload": True,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return [
            VectorMatch(
                chunk_id=int(item["id"]),
                hospital_id=int(item["payload"]["hospital_id"]),
                score=float(item["score"]),
            )
            for item in response.json()["result"]
        ]
