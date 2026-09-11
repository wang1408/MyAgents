"""Alibaba Cloud Model Studio models through LangChain's OpenAI adapter.

The endpoint is intentionally supplied entirely by :class:`Settings`: Model
Studio workspaces are regional and source code must not select a tenant.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from typing import Any

from app.core.config import Settings


logger = logging.getLogger(__name__)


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
        self, *, messages: list[dict[str, str]], structured_state: dict[str, Any],
        context: dict[str, Any] | None = None,
    ):
        # Keep the output contract at the workflow boundary, not in routes.
        from app.agent.pre_consultation.provider import (
            CollectionOutput,
            PreConsultationProviderError,
        )

        prompt = (
            "你是预问诊信息采集助手。只能收集症状信息，不诊断、开处方、给药物剂量或"
            "推荐最终挂号科室。根据对话更新结构化字段；仍有缺失时提出1到3个自然追问。"
            "必须返回符合约定字段的 JSON 对象。"
            "extracted_state 只能使用以下英文键：chief_complaint、onset、duration、"
            "severity、trend、associated_symptoms、medical_history、allergies、"
            "current_medications、patient_context。不得使用 symptom 或任何其他别名。"
            "普通信息采集轮次的 assistant_reply 必须为 null；禁止展示“已记录”“已更新”或"
            "任何字段名、字段值等内部抽取过程。仅在用户直接提问需要简短说明或需要安全说明"
            "时才填写 assistant_reply，且禁止在其中提出或重述追问；所有追问必须且只能放入"
            "follow_up_questions。"
            "每轮最多提出一个简短、口语化的合并追问，避免罗列示例或重复已收集的信息。"
            "用户回答“都没有”“没有”或“无”时，应结合上一轮问题，将对应的既往史、"
            "过敏史、用药或伴随症状标记为“无”，不要再次追问。"
            "只能追问仍为空的以下摘要字段：主诉、起病时间、持续时间、严重程度、变化趋势、"
            "伴随症状、既往史、过敏史、当前用药。不得询问饮食诱因、空腹/餐后变化、"
            "家族史、生活压力、头痛部位等摘要字段之外的信息；当前状态已有的字段绝不重复问。"
            "不得把未由用户明确提及或确认的具体症状写入 extracted_state，也不得把它作为"
            "追问前提。例如，未确认“头痛”时，不能问“头痛从什么时候开始”；如需了解"
            "时间、程度或趋势，请使用“这种不适”或“刚才提到的不适”等中性表述。"
            "当前结构化状态："
            + json.dumps(structured_state, ensure_ascii=False)
            + "\n本轮受限上下文（只能用于理解流程，不得当作用户已确认事实）："
            + json.dumps(context or {}, ensure_ascii=False)
        )
        try:
            # qwen-plus supports JSON Object mode in the OpenAI-compatible API.
            # Its JSON Schema support is not universal and can cause long or
            # timed-out multi-turn requests. Pydantic still strictly validates
            # the returned object at this application boundary.
            model = self._factory.chat(temperature=0).with_structured_output(
                CollectionOutput, method="json_mode"
            )
            result = await model.ainvoke(
                [{"role": "system", "content": prompt}, *messages]
            )
            return CollectionOutput.model_validate(result)
        except Exception as exc:  # Provider details must not leak to medical UX.
            # Record only the exception category: it is enough to distinguish
            # timeout, connectivity, and schema problems without logging PHI,
            # provider responses, or credentials.
            logger.warning("Bailian pre-consultation collection failed: %s", type(exc).__name__)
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


class BailianDepartmentRouteModel:
    """LangChain structured-output adapter for evidence-backed routing.

    The prompt contains only post-filter, current-hospital evidence. A
    separate deterministic fact checker validates the returned resource and
    citation IDs before anything is shown to a user.
    """

    def __init__(self, settings: Settings) -> None:
        self._chat = BailianModelFactory(settings).chat(temperature=0)

    def draft(self, task, *, evidence, candidate_department_ids):
        from app.agent.department_route import DepartmentRouteDraft, evidence_for_prompt

        prompt = (
            "你是院内科室路由解释器。只能基于下列已通过医院范围过滤的证据生成解释。"
            "不能诊断、不能创建科室、不能引用未列出的 citation_id。department_id 必须来自候选集合，"
            "citation_ids 必须来自证据且能支持该科室。confidence 是路由证据可信度，不是疾病概率。\n"
            f"候选科室: {sorted(candidate_department_ids)}\n"
            f"查询: {task.query}\n"
            "证据:\n" + json.dumps(
                list(evidence_for_prompt(SimpleNamespace(evidence=evidence))),
                ensure_ascii=False,
            )
        )
        result = self._chat.with_structured_output(DepartmentRouteDraft).invoke(prompt)
        return DepartmentRouteDraft.model_validate(result)
