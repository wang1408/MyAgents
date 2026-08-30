import re
from dataclasses import dataclass
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import Settings


class ProviderUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class OcrResult:
    text: str
    confidence: float


class OcrProvider(Protocol):
    def extract(self, content: bytes, media_type: str) -> OcrResult: ...


class FakeOcrProvider:
    """Deterministic test fake: text may follow a valid image/PDF header."""

    def extract(self, content: bytes, media_type: str) -> OcrResult:
        del media_type
        decoded = content.decode("utf-8", errors="ignore")
        text = decoded.replace("%PDF-", "", 1).strip("\x00\r\n \t")
        if not text:
            raise ProviderUnavailable("fake OCR has no deterministic text")
        return OcrResult(text=text, confidence=0.9)


class HttpPaddleOcrProvider:
    def __init__(self, settings: Settings) -> None:
        self.url = settings.paddleocr_api_url
        self.api_key = settings.paddleocr_api_key
        self.timeout = settings.report_ocr_timeout_seconds

    def extract(self, content: bytes, media_type: str) -> OcrResult:
        if not self.url:
            raise ProviderUnavailable("PaddleOCR is not configured")
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            response = httpx.post(
                self.url,
                headers=headers,
                files={"file": ("report", content, media_type)},
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            text = str(data["text"]).strip()
            confidence = float(data["confidence"])
            if not text or not 0 <= confidence <= 1:
                raise ValueError("invalid OCR result")
            return OcrResult(text, confidence)
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise ProviderUnavailable("PaddleOCR request failed") from exc


class ReportAgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    interpretation: str = Field(min_length=1, max_length=4000)

    @field_validator("interpretation")
    @classmethod
    def safe_boundary(cls, value: str) -> str:
        forbidden = (
            "确诊为", "诊断为", "患有", "建议服用", "请服用", "建议使用",
            "应使用", "剂量", "立即停药", "自行停药", "处方",
        )
        unsafe_patterns = (
            r"(?:患者|你|您)?就是.{0,20}(?:癌|炎|病|症)",
            r"\d+(?:\.\d+)?\s*(?:mg|g|ml|μg|片|粒|次)(?:\b|，|,|。)",
            r"(?:阿司匹林|布洛芬|对乙酰氨基酚|抗生素)",
        )
        if any(item in value for item in forbidden) or any(
            re.search(pattern, value, re.I) for pattern in unsafe_patterns
        ):
            raise ValueError("report interpretation crosses medical boundary")
        return value


class ReportAgentProvider(Protocol):
    name: str
    def interpret(self, evidence: list[dict]) -> ReportAgentOutput: ...
