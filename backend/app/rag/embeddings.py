import httpx


class HttpEmbeddingProvider:
    def __init__(self, url: str, api_key: str, model: str, timeout: float) -> None:
        self.url = url
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = httpx.post(
            self.url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": texts},
            timeout=self.timeout,
        )
        response.raise_for_status()
        ordered = sorted(response.json()["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in ordered]
