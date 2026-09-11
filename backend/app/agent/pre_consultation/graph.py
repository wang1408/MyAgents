"""LangGraph implementation of the pre-consultation collection workflow.

The graph contains real domain transitions: context assembly, deterministic
safety screening, provider extraction, typed validation, reconciliation and a
deterministic question/summary gate. LangGraph is an orchestration adapter;
facts are still committed only through the typed ledger at this boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, TypedDict

from pydantic import ValidationError

from app.agent.context import ContextAssembler
from app.agent.skills import SkillLoader
from app.agent.skills.loader import SkillPackage
from app.agent.pre_consultation.facts import FactLedger, FactProposal, proposals_from_mapping
from app.agent.pre_consultation.provider import (
    CollectionOutput,
    PreConsultationProvider,
    PreConsultationProviderError,
    collect_from_provider,
)
from app.agent.pre_consultation.safety import RedFlagEngine


class PreConsultationGraphState(TypedDict, total=False):
    messages: list[dict[str, Any]]
    structured_state: dict[str, Any]
    current_input: str
    turn_id: str
    context: dict[str, Any]
    context_envelope: Any
    risk_matches: list[dict[str, str]]
    provider_output: dict[str, Any]
    typed_proposals: list[dict[str, Any]]
    ledger: dict[str, Any]
    missing_fields: list[str]
    output: dict[str, Any]
    degraded: bool


@dataclass(frozen=True, slots=True)
class PreConsultationGraphResult:
    output: CollectionOutput
    risk_matches: tuple[dict[str, str], ...] = ()
    structured_state: dict[str, Any] | None = None
    typed_proposals: tuple[dict[str, Any], ...] = ()
    context: dict[str, Any] | None = None
    degraded: bool = False


class PreConsultationGraph:
    """Compile and invoke one bounded collection turn."""

    def __init__(
        self,
        provider: PreConsultationProvider,
        *,
        red_flags: RedFlagEngine | None = None,
        fallback: Callable[[dict[str, Any], str], CollectionOutput] | None = None,
        checkpointer: Any | None = None,
        skill_package: SkillPackage | None = None,
    ) -> None:
        self.provider = provider
        self.red_flags = red_flags or RedFlagEngine()
        self.fallback = fallback
        self.skill_package = skill_package or self._default_skill()
        self._graph = self._build(checkpointer)

    @staticmethod
    def _default_skill() -> SkillPackage | None:
        root = Path(__file__).resolve().parents[3] / "skills"
        try:
            packages = SkillLoader(root).load_all()
        except (OSError, ValueError):
            return None
        return next(
            (item for item in packages if item.manifest.id == "preconsult.collect.v1"),
            None,
        )

    def _build(self, checkpointer: Any | None):
        # Keep the SDK import at the runtime boundary so domain tests do not
        # require a LangGraph installation just to import fact contracts.
        from langgraph.graph import END, START, StateGraph

        builder = StateGraph(PreConsultationGraphState)
        builder.add_node("load_context", self._load_context)
        builder.add_node("safety_scan", self._safety_scan)
        builder.add_node("extract_facts", self._extract_facts)
        builder.add_node("validate_facts", self._validate_facts)
        builder.add_node("reconcile_facts", self._reconcile_facts)
        builder.add_node("choose_action", self._choose_action)
        builder.add_node("emergency", self._emergency)
        builder.add_node("ask_user", self._ask_user)
        builder.add_node("summary_review", self._summary_review)

        builder.add_edge(START, "load_context")
        builder.add_edge("load_context", "safety_scan")
        builder.add_conditional_edges(
            "safety_scan",
            self._route_after_safety,
            {"emergency": "emergency", "collect": "extract_facts"},
        )
        builder.add_edge("extract_facts", "validate_facts")
        builder.add_edge("validate_facts", "reconcile_facts")
        builder.add_edge("reconcile_facts", "choose_action")
        builder.add_conditional_edges(
            "choose_action",
            self._route_after_action,
            {"ask_user": "ask_user", "summary_review": "summary_review"},
        )
        builder.add_edge("emergency", END)
        builder.add_edge("ask_user", END)
        builder.add_edge("summary_review", END)
        return builder.compile(checkpointer=checkpointer)

    async def ainvoke(
        self,
        *,
        messages: list[dict[str, Any]],
        structured_state: dict[str, Any],
        turn_id: str,
        context: dict[str, Any] | None = None,
        config: dict[str, Any] | None = None,
    ) -> PreConsultationGraphResult:
        current_input = next(
            (
                str(item.get("content", ""))
                for item in reversed(messages)
                if item.get("role") == "user"
            ),
            "",
        )
        initial: PreConsultationGraphState = {
            "messages": messages[-12:],
            "structured_state": dict(structured_state),
            "current_input": current_input,
            "turn_id": turn_id,
            "context": context or {},
        }
        result = await self._graph.ainvoke(initial, config=config)
        output = CollectionOutput.model_validate(result["output"])
        return PreConsultationGraphResult(
            output=output,
            risk_matches=tuple(result.get("risk_matches", [])),
            structured_state=dict(
                result.get("ledger", {}).get("legacy", output.extracted_state)
            ),
            typed_proposals=tuple(result.get("typed_proposals", [])),
            context=result.get("context"),
            degraded=bool(result.get("degraded", False)),
        )

    async def _load_context(self, state: PreConsultationGraphState) -> dict[str, Any]:
        assembler = ContextAssembler(max_history_messages=8, max_evidence_items=0)
        envelope = assembler.assemble(
            system_policy=(
                "只做预问诊信息采集；不诊断、不处方、不提供剂量、不推荐最终挂号科室。"
                "未经用户确认的事实只能作为 proposed facts。"
            ),
            task={"type": "pre_consultation_collection", "turn_id": state["turn_id"]},
            current_input=state["current_input"] or "继续收集当前情况",
            proposed_facts=tuple(
                {"fact_id": key, "value": value}
                for key, value in state["structured_state"].items()
            ),
            recent_messages=state["messages"],
            skill=self._skill_context(),
        )
        return {
            "context_envelope": envelope,
            "context": {
                "system_policy": envelope.system_policy,
                "task": envelope.task,
                "current_input": envelope.current_input,
                "proposed_facts": envelope.proposed_facts,
                "recent_messages": envelope.recent_messages,
                "skill": envelope.skill,
            },
        }

    def _skill_context(self) -> dict[str, Any]:
        package = self.skill_package
        if package is None:
            return {"name": "preconsult-collect", "version": "fallback"}
        return {
            "id": package.manifest.id,
            "name": "-".join(package.manifest.id.split(".")[:-1]),
            "version": package.manifest.version,
            "purpose": package.manifest.purpose,
            "instructions": package.instructions,
            "content_hash": package.content_hash,
        }

    def _safety_scan(self, state: PreConsultationGraphState) -> dict[str, Any]:
        previous = [
            str(item.get("content", ""))
            for item in state["messages"][:-1]
            if item.get("role") == "user"
        ]
        matches = self.red_flags.scan(state["current_input"], previous)
        return {"risk_matches": [item.as_dict() for item in matches]}

    @staticmethod
    def _route_after_safety(state: PreConsultationGraphState) -> str:
        return "emergency" if state.get("risk_matches") else "collect"

    async def _extract_facts(self, state: PreConsultationGraphState) -> dict[str, Any]:
        try:
            output = await collect_from_provider(
                self.provider,
                messages=[
                    {"role": item["role"], "content": item["content"]}
                    for item in state["messages"]
                ],
                structured_state=dict(state["structured_state"]),
                context=dict(state.get("context", {})),
            )
            return {"provider_output": output.model_dump(mode="python"), "degraded": False}
        except (PreConsultationProviderError, ValidationError, AttributeError, RuntimeError):
            if self.fallback is None:
                raise
            output = self.fallback(state["structured_state"], state["current_input"])
            return {"provider_output": output.model_dump(mode="python"), "degraded": True}

    def _validate_facts(self, state: PreConsultationGraphState) -> dict[str, Any]:
        output = CollectionOutput.model_validate(state["provider_output"])
        proposals = proposals_from_mapping(
            output.extracted_state,
            source="model" if not state.get("degraded") else "rule",
            turn_id=state["turn_id"],
            source_span=state["current_input"],
            confidence=0.8 if not state.get("degraded") else 0.55,
        )
        return {
            "provider_output": output.model_dump(mode="python"),
            # Keep enum/model values in Python form until reconciliation. A
            # JSON round-trip would turn Trend into a string and defeat the
            # key/value type invariant at the next graph node.
            "typed_proposals": [item.model_dump(mode="python") for item in proposals],
        }

    def _reconcile_facts(self, state: PreConsultationGraphState) -> dict[str, Any]:
        existing = proposals_from_mapping(
            state["structured_state"], source="user", turn_id="prior", confidence=1.0
        )
        ledger = FactLedger().reconcile(existing)
        proposals = tuple(FactProposal.model_validate(item) for item in state.get("typed_proposals", []))
        ledger = ledger.reconcile(proposals)
        missing = [item.value for item in ledger.missing()]
        return {
            "ledger": {
                "legacy": ledger.as_legacy_dict(),
                "facts": {
                    key.value: value.model_dump(mode="json")
                    for key, value in ledger.facts.items()
                },
            },
            "missing_fields": missing,
        }

    def _choose_action(self, state: PreConsultationGraphState) -> dict[str, Any]:
        output = CollectionOutput.model_validate(state["provider_output"])
        missing = list(state.get("missing_fields", []))
        if missing:
            data = output.model_dump(mode="python")
            data.update(
                extracted_state=dict(state["ledger"]["legacy"]),
                missing_fields=missing,
                # Keep the provider suggestion auditable for streaming/UI
                # consumers, while ConsultationService owns the authoritative
                # deterministic question rendered in agent_reply.
                follow_up_questions=output.follow_up_questions or [self._question_for(missing)],
                ready_for_summary=False,
            )
        else:
            data = output.model_dump(mode="python")
            data.update(
                extracted_state=dict(state["ledger"]["legacy"]),
                missing_fields=[],
                follow_up_questions=[],
                ready_for_summary=True,
            )
        return {"output": data}

    @staticmethod
    def _route_after_action(state: PreConsultationGraphState) -> str:
        return "summary_review" if not state.get("missing_fields") else "ask_user"

    def _emergency(self, state: PreConsultationGraphState) -> dict[str, Any]:
        return {
            "output": CollectionOutput(
                extracted_state=dict(state["structured_state"]),
                missing_fields=[],
                follow_up_questions=[],
                assistant_reply="你描述的情况可能需要立即就医，请尽快联系急救或前往就近急诊。",
                ready_for_summary=True,
            ).model_dump(mode="python")
        }

    @staticmethod
    def _ask_user(state: PreConsultationGraphState) -> dict[str, Any]:
        return {}

    @staticmethod
    def _summary_review(state: PreConsultationGraphState) -> dict[str, Any]:
        return {}

    @staticmethod
    def _question_for(missing: list[str]) -> str:
        needed = set(missing)
        if "chief_complaint" in needed:
            return "想先了解一下，这次最困扰你的不适是什么？"
        if needed & {"onset", "duration"}:
            return "这种不适是从什么时候开始的，已经持续多久了？"
        if needed & {"trend", "severity"}:
            return "现在不适大概有多严重，是在加重、缓解，还是没什么变化？"
        if "associated_symptoms" in needed:
            return "除了刚才提到的不适，还有其他不舒服吗？没有的话回复“没有”即可。"
        return "有既往病史、过敏或正在用药吗？都没有的话回复“都没有”即可。"


class PreConsultationAgent:
    """Compatibility facade backed by the real multi-node LangGraph."""

    def __init__(self, provider: PreConsultationProvider) -> None:
        self.provider = provider

    async def invoke(
        self,
        *,
        messages: list[dict[str, str]],
        structured_state: dict[str, Any],
    ) -> CollectionOutput:
        result = await PreConsultationGraph(self.provider).ainvoke(
            messages=messages,
            structured_state=structured_state,
            turn_id="compatibility-turn",
        )
        return result.output


__all__ = ["PreConsultationAgent", "PreConsultationGraph", "PreConsultationGraphResult"]
