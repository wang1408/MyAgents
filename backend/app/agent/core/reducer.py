"""Deterministic observation reducer and progress checks."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from ._immutability import stable_fingerprint, same_scope
from .evidence import EvidenceSet
from .observations import EvidenceUpdateMode, FactOperation, Observation
from .state import AgentState


class ReducerError(ValueError):
    """Base error for an observation that cannot be applied."""


class ObservationTaskMismatch(ReducerError):
    """The observation belongs to a different task."""


class EvidenceScopeViolation(ReducerError):
    """An observation attempted to cross the task's hospital boundary."""


@dataclass(frozen=True, slots=True)
class NoProgressPolicy:
    """Pure policy data used by Runtime when deciding whether to stop."""

    limit: int = 2

    def __post_init__(self) -> None:
        if not isinstance(self.limit, int) or isinstance(self.limit, bool) or self.limit < 1:
            raise ValueError("no-progress limit must be a positive integer")

    def reached(self, streak: int) -> bool:
        return streak >= self.limit


def _semantic_view(state: AgentState) -> dict[str, Any]:
    """Fields whose change represents useful agent progress."""

    return {
        "facts": state.facts,
        "fact_provenance": state.fact_provenance,
        "messages": state.messages,
        "evidence": state.evidence,
    }


def _validate_evidence_scope(
    state: AgentState,
    evidence: EvidenceSet,
) -> EvidenceSet:
    task_scope = state.task.hospital_id
    current_scope = state.evidence.hospital_id if state.evidence is not None else None
    incoming_scope = evidence.hospital_id

    if (
        task_scope is not None
        and incoming_scope is not None
        and not same_scope(task_scope, incoming_scope)
    ):
        raise EvidenceScopeViolation(
            "observation evidence does not match the task hospital"
        )
    if (
        current_scope is not None
        and incoming_scope is not None
        and not same_scope(current_scope, incoming_scope)
    ):
        raise EvidenceScopeViolation(
            "observation evidence does not match the current evidence scope"
        )

    if incoming_scope is None:
        scope = task_scope if task_scope is not None else current_scope
        if scope is not None and not evidence.items:
            return EvidenceSet.empty(scope)
    return evidence


def _content_candidate(state: AgentState, observation: Observation) -> AgentState:
    """Apply only observable content changes, without progress bookkeeping."""

    facts = dict(state.facts)
    provenance = dict(state.fact_provenance)
    for update in observation.facts:
        if update.operation is FactOperation.REMOVE:
            facts.pop(update.key, None)
            provenance.pop(update.key, None)
        else:
            facts[update.key] = update.value
            provenance[update.key] = update

    evidence = state.evidence
    if observation.evidence is not None:
        incoming = _validate_evidence_scope(state, observation.evidence)
        if observation.evidence_mode is EvidenceUpdateMode.MERGE:
            base = evidence or EvidenceSet.empty(
                incoming.hospital_id
                if incoming.hospital_id is not None
                else state.task.hospital_id
            )
            evidence = base.merge(incoming)
        else:
            evidence = incoming

    return replace(
        state,
        facts=facts,
        fact_provenance=provenance,
        messages=state.messages + observation.messages,
        evidence=evidence,
    )


def semantic_fingerprint(state: AgentState) -> str:
    """Fingerprint facts, messages, and evidence while ignoring usage counters."""

    return stable_fingerprint(_semantic_view(state))


def would_make_progress(state: AgentState, observation: Observation) -> bool:
    """Return whether applying the observation changes semantic state."""

    if not isinstance(observation, Observation):
        raise TypeError("observation must be an Observation")
    if observation.task_id is not None and observation.task_id != state.task_id:
        raise ObservationTaskMismatch(
            "observation task_id does not match state task_id"
        )
    before = semantic_fingerprint(state)
    after = semantic_fingerprint(_content_candidate(state, observation))
    return before != after


def is_no_progress(
    state: AgentState,
    observation: Observation | None = None,
) -> bool:
    """Check an observation or an already reduced state's no-progress status."""

    if observation is not None:
        return not would_make_progress(state, observation)
    return state.no_progress_reached


def no_progress_reached(state: AgentState) -> bool:
    """Functional alias useful to runtimes and callers."""

    return state.no_progress_reached


def apply_observation(state: AgentState, observation: Observation) -> AgentState:
    """Return a new state after one observation.

    The input state is never mutated. Direct model decisions are not accepted
    here; only an Observation can advance facts, evidence, messages, and usage
    counters.
    """

    if not isinstance(state, AgentState):
        raise TypeError("state must be an AgentState")
    if not isinstance(observation, Observation):
        raise TypeError("observation must be an Observation")
    if observation.task_id is not None and observation.task_id != state.task_id:
        raise ObservationTaskMismatch(
            "observation task_id does not match state task_id"
        )

    before = semantic_fingerprint(state)
    candidate = _content_candidate(state, observation)
    after = semantic_fingerprint(candidate)
    changed = before != after
    streak = 0 if changed else state.no_progress_streak + 1
    progress_fingerprint = after if changed else state.last_progress_fingerprint

    return replace(
        candidate,
        iterations=state.iterations + observation.iteration_delta,
        model_calls=state.model_calls + observation.model_calls,
        tool_calls=state.tool_calls + observation.tool_calls,
        retries=state.retries + observation.retries,
        no_progress_streak=streak,
        last_progress_fingerprint=progress_fingerprint,
        last_observation_id=observation.observation_id or state.last_observation_id,
    )


reduce_observation = apply_observation
