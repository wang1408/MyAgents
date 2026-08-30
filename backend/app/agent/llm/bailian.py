"""Alibaba Cloud Model Studio models through LangChain's OpenAI adapter.

The endpoint is intentionally supplied entirely by :class:`Settings`: Model
Studio workspaces are regional and source code must not select a tenant.
"""

from __future__ import annotations

import json
from typing import Any

from app.core.config import Settings


class BailianUnavailable(RuntimeError):
    """Raised when a required Bailian model cannot safely be used."""


class BailianModelFactory:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def chat(self, *, temperature: float = 0):
        if not self.settings.bailian_api_key or not self.settings.bailian_base_url:
            raise BailianUnavailable("Bailian OpenAI-compatible API is not configured")
        # Imported lazily so deterministic unit tests do not require optional
        # provider packages merely to create a FastAPI test application.
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=self.settings.bailian_chat_model,
            api_key=self.settings.bailian_api_key,
            base_url=self.settings.bailian_base_url.rstrip("/"),
            temperature=temperature,
            timeout=self.settings.bailian_request_timeout_seconds,
            # Interactive pre-consultation should fail over promptly instead
            # of making users wait through a second identical request.
            max_retries=0,
        )

    def embeddings(self):
        if not self.settings.bailian_api_key or not self.settings.bailian_base_url:
            raise BailianUnavailable("Bailian OpenAI-compatible API is not configured")
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            model=self.settings.bailian_embedding_model,
            api_key=self.settings.bailian_api_key,
            base_url=self.settings.bailian_base_url.rstrip("/"),
            request_timeout=self.settings.bailian_request_timeout_seconds,
            max_retries=1,
            # Model Studio's compatible embedding endpoint accepts text
            # strings, not the token-id arrays produced by LangChain's
            # OpenAI-specific length-safe preprocessing.
            check_embedding_ctx_length=False,
        )


class BailianEmbeddingProvider:
    """Adapter from LangChain embeddings to the existing vector-store port."""

    def __init__(self, settings: Settings) -> None:
        self._embeddings = BailianModelFactory(settings).embeddings()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._embeddings.embed_documents(texts)


class BailianPreConsultationProvider:
    """LangChain structured-output implementation of the collection provider."""

    def __init__(self, settings: Settings) -> None:
        self._factory = BailianModelFactory(settings)

    async def acollect(
        self, *, messages: list[dict[str, str]], structured_state: dict[str, Any]
    ):
        # Keep the output contract at the workflow boundary, not in routes.
        from app.agent.pre_consultation.provider import (
            CollectionOutput,
            PreConsultationProviderError,
        )

        prompt = (
            "你是预问诊信息采集助手。只能收集症状信息，不诊断、开处方、给药物剂量或"
            "推荐最终挂号科室。根据对话更新结构化字段；仍有缺失时提出1到3个自然追问。"
            "extracted_state 只能使用以下英文键：chief_complaint、onset、duration、"
            "severity、trend、associated_symptoms、medical_history、allergies、"
            "current_medications、patient_context。不得使用 symptom 或任何其他别名。"
            "assistant_reply 只能是简短确认或安全说明，禁止在其中提出或重述追问；"
            "所有追问必须且只能放入 follow_up_questions。"
            "每轮最多提出一个简短、口语化的合并追问，避免罗列示例或重复已收集的信息。"
            "用户回答“都没有”“没有”或“无”时，应结合上一轮问题，将对应的既往史、"
            "过敏史、用药或伴随症状标记为“无”，不要再次追问。"
            "只能追问仍为空的以下摘要字段：主诉、起病时间、持续时间、严重程度、变化趋势、"
            "伴随症状、既往史、过敏史、当前用药。不得询问饮食诱因、空腹/餐后变化、"
            "家族史、生活压力、头痛部位等摘要字段之外的信息；当前状态已有的字段绝不重复问。"
            "当前结构化状态："
            + json.dumps(structured_state, ensure_ascii=False)
        )
        try:
            model = self._factory.chat(temperature=0).with_structured_output(CollectionOutput)
            result = await model.ainvoke(
                [{"role": "system", "content": prompt}, *messages]
            )
            return CollectionOutput.model_validate(result)
        except Exception as exc:  # Provider details must not leak to medical UX.
            raise PreConsultationProviderError(
                "Bailian request or output validation failed"
            ) from exc


class BailianReportAgent:
    """LangChain implementation of the report explanation provider protocol."""

    name = "bailian"

    def __init__(self, settings: Settings) -> None:
        self._chat = BailianModelFactory(settings).chat(temperature=0)

    def interpret(self, evidence: list[dict[str, Any]]):
        from app.agent.report_interpretation.providers import (
            ProviderUnavailable,
            ReportAgentOutput,
        )

        prompt = (
            "你是独立的报告文字解释助手。只能解释给定证据；不能诊断、给处方、药名、"
            "剂量或停药建议；出现的数值必须来自 source_text。"
            "证据：" + json.dumps(evidence, ensure_ascii=False)
        )
        try:
            result = self._chat.with_structured_output(ReportAgentOutput).invoke(prompt)
            return ReportAgentOutput.model_validate(result)
        except Exception as exc:
            raise ProviderUnavailable("Bailian report agent failed") from exc
