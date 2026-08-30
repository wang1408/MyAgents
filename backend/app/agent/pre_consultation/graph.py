"""LangGraph workflow for pre-consultation information collection.

Database writes intentionally stay in the service, making graph retries safe.
"""

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agent.pre_consultation.provider import (
    CollectionOutput,
    PreConsultationProvider,
    collect_from_provider,
)


class PreConsultationState(TypedDict):
    """Small state passed between agent nodes."""

    messages: list[dict[str, str]]
    structured_state: dict[str, Any]
    output: CollectionOutput | None


class PreConsultationAgent:
    """Compiled graph wrapper; more clinical collection nodes can be added here."""

    def __init__(self, provider: PreConsultationProvider) -> None:
        self.provider = provider
        builder = StateGraph(PreConsultationState)
        builder.add_node("collect_information", self._collect_information)
        builder.add_edge(START, "collect_information")
        builder.add_edge("collect_information", END)
        self.graph = builder.compile()

    async def _collect_information(
        self, state: PreConsultationState
    ) -> dict[str, CollectionOutput]:
        output = await collect_from_provider(
            self.provider,
            messages=state["messages"],
            structured_state=state["structured_state"],
        )
        return {"output": output}

    async def invoke(
        self,
        *,
        messages: list[dict[str, str]],
        structured_state: dict[str, Any],
    ) -> CollectionOutput:
        # Keep enough recent context for natural dialogue and extraction while
        # preventing an abandoned session from growing without bound.
        result = await self.graph.ainvoke(
            {"messages": messages[-12:], "structured_state": structured_state, "output": None}
        )
        output = result.get("output")
        if output is None:
            raise RuntimeError("pre-consultation graph returned no output")
        return output
