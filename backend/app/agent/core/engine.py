"""Minimal framework-free agent core boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .decisions import Decision
from .observations import Observation
from .ports import ModelPort
from .reducer import apply_observation
from .state import AgentState


@dataclass(frozen=True, slots=True)
class AgentCore:
    """Coordinate model proposals and observation reduction.

    This class deliberately does not execute tools, enforce budgets, or call
    external systems. Those responsibilities belong to Runtime adapters.
    """

    model: ModelPort

    def decide(
        self,
        state: AgentState,
        *,
        context: Mapping[str, Any] | None = None,
    ) -> Decision:
        if not isinstance(state, AgentState):
            raise TypeError("state must be an AgentState")
        decision = self.model.decide(state, context=context)
        if not isinstance(decision, Decision):
            raise TypeError("ModelPort must return a Decision")
        decision.validate()
        return decision

    @staticmethod
    def observe(state: AgentState, observation: Observation) -> AgentState:
        """Advance state through the deterministic reducer only."""

        return apply_observation(state, observation)


CoreEngine = AgentCore
