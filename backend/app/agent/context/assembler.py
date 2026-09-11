from __future__ import annotations

from hashlib import sha256
import json
from typing import Any, Iterable, Mapping

from app.agent.context.models import ContextEnvelope, ContextSource


class ContextAssembler:
    """Builds one bounded, inspectable input without ORM or SDK objects."""

    def __init__(self, *, max_history_messages: int = 8, max_evidence_items: int = 10) -> None:
        if max_history_messages < 0 or max_evidence_items < 0:
            raise ValueError("context limits cannot be negative")
        self.max_history_messages = max_history_messages
        self.max_evidence_items = max_evidence_items

    def assemble(
        self,
        *,
        system_policy: str,
        task: Mapping[str, Any],
        current_input: str,
        confirmed_facts: Iterable[Mapping[str, Any]] = (),
        proposed_facts: Iterable[Mapping[str, Any]] = (),
        recent_messages: Iterable[Mapping[str, str]] = (),
        memory_hints: Iterable[Mapping[str, Any]] = (),
        skill: Mapping[str, Any],
        evidence: Iterable[Mapping[str, Any]] = (),
    ) -> ContextEnvelope:
        current = current_input.strip()
        if not system_policy.strip() or not current:
            raise ValueError("system policy and current input are required")

        task_data = self._plain(task)
        confirmed = tuple(self._plain(item) for item in confirmed_facts)
        proposed = tuple(self._plain(item) for item in proposed_facts)
        all_messages = tuple(self._plain(item) for item in recent_messages)
        messages = all_messages[-self.max_history_messages :] if self.max_history_messages else ()
        memories = tuple(self._plain(item) for item in memory_hints)
        skill_data = self._plain(skill)
        selected_evidence = tuple(self._plain(item) for item in evidence)[: self.max_evidence_items]

        sources: list[ContextSource] = [self._source("current_input", "current", current)]
        sources.extend(
            self._source("fact", str(item.get("fact_id", index)), item)
            for index, item in enumerate((*confirmed, *proposed), 1)
        )
        sources.extend(
            self._source("memory", str(item.get("memory_id", index)), item)
            for index, item in enumerate(memories, 1)
        )
        sources.extend(
            self._source("evidence", str(item.get("evidence_id", index)), item)
            for index, item in enumerate(selected_evidence, 1)
        )

        return ContextEnvelope(
            system_policy=system_policy.strip(),
            task=task_data,
            current_input=current,
            confirmed_facts=confirmed,
            proposed_facts=proposed,
            recent_messages=messages,
            memory_hints=memories,
            skill=skill_data,
            evidence=selected_evidence,
            provenance=tuple(sources),
        )

    @staticmethod
    def _plain(value: Mapping[str, Any]) -> dict[str, Any]:
        data = dict(value)
        json.dumps(data, ensure_ascii=False, sort_keys=True)
        return data

    @staticmethod
    def _source(kind: str, source_id: str, value: Any) -> ContextSource:
        serialized = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return ContextSource(kind, source_id, sha256(serialized.encode("utf-8")).hexdigest())
