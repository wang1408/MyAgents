from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ContextSource:
    kind: str
    source_id: str
    content_hash: str


@dataclass(frozen=True)
class ContextEnvelope:
    system_policy: str
    task: dict[str, Any]
    current_input: str
    confirmed_facts: tuple[dict[str, Any], ...]
    proposed_facts: tuple[dict[str, Any], ...]
    recent_messages: tuple[dict[str, str], ...]
    memory_hints: tuple[dict[str, Any], ...]
    skill: dict[str, Any]
    evidence: tuple[dict[str, Any], ...]
    provenance: tuple[ContextSource, ...]

