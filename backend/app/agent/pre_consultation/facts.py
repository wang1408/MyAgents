"""Typed fact ledger for pre-consultation.

The LLM may propose facts, but it cannot write an untyped dictionary into the
workflow.  Every value is normalized, carries provenance, and remains
``proposed`` until a user confirms the summary.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class FactKey(StrEnum):
    CHIEF_COMPLAINT = "chief_complaint"
    ONSET = "onset"
    DURATION = "duration"
    SEVERITY = "severity"
    TREND = "trend"
    ASSOCIATED_SYMPTOMS = "associated_symptoms"
    MEDICAL_HISTORY = "medical_history"
    ALLERGIES = "allergies"
    CURRENT_MEDICATIONS = "current_medications"
    PATIENT_CONTEXT = "patient_context"


class FactStatus(StrEnum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class Polarity(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    UNKNOWN = "unknown"


class Trend(StrEnum):
    WORSENING = "worsening"
    IMPROVING = "improving"
    STABLE = "stable"
    FLUCTUATING = "fluctuating"
    UNKNOWN = "unknown"


class DurationValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    amount: float = Field(gt=0, le=100000)
    unit: Literal["minute", "hour", "day", "week", "month", "year"]
    raw_text: str = Field(min_length=1, max_length=100)


class SeverityValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    level: Literal["mild", "moderate", "severe", "unknown"]
    score: int | None = Field(default=None, ge=0, le=10)
    raw_text: str = Field(min_length=1, max_length=100)


class PatientContextValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    age: int | None = Field(default=None, ge=0, le=130)
    biological_sex: Literal["female", "male", "intersex", "unknown"] = "unknown"
    pregnancy_status: Literal["pregnant", "not_pregnant", "unknown"] = "unknown"
    special_population: tuple[str, ...] = ()


FactValue = str | tuple[str, ...] | DurationValue | SeverityValue | Trend | PatientContextValue


class FactProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: Literal["user", "model", "rule", "system", "user_correction"]
    turn_id: str = Field(min_length=1, max_length=100)
    source_span: str | None = Field(default=None, max_length=500)
    confidence: float = Field(default=0, ge=0, le=1)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class FactProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: FactKey
    value: FactValue
    polarity: Polarity = Polarity.UNKNOWN
    status: FactStatus = FactStatus.PROPOSED
    provenance: FactProvenance

    @model_validator(mode="after")
    def validate_key_value_pair(self) -> "FactProposal":
        value = self.value
        valid = {
            FactKey.CHIEF_COMPLAINT: (str,),
            FactKey.ONSET: (str,),
            FactKey.DURATION: (DurationValue,),
            FactKey.SEVERITY: (SeverityValue,),
            FactKey.TREND: (Trend,),
            FactKey.ASSOCIATED_SYMPTOMS: (tuple,),
            FactKey.MEDICAL_HISTORY: (tuple,),
            FactKey.ALLERGIES: (tuple,),
            FactKey.CURRENT_MEDICATIONS: (tuple,),
            FactKey.PATIENT_CONTEXT: (PatientContextValue,),
        }
        if not isinstance(value, valid[self.key]):
            raise ValueError(f"value type does not match fact key {self.key.value}")
        return self


class FactLedger(BaseModel):
    """Latest proposal for each field, with confirmed values protected."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    facts: dict[FactKey, FactProposal] = Field(default_factory=dict)

    def reconcile(self, proposals: tuple[FactProposal, ...]) -> "FactLedger":
        current = dict(self.facts)
        for proposal in proposals:
            old = current.get(proposal.key)
            if old is not None and old.status is FactStatus.CONFIRMED:
                continue
            current[proposal.key] = proposal
        return FactLedger(facts=current)

    def confirm(self, values: Mapping[str, Any], *, turn_id: str) -> "FactLedger":
        proposals = proposals_from_mapping(values, source="user_correction", turn_id=turn_id, confidence=1.0)
        current = dict(self.facts)
        for proposal in proposals:
            current[proposal.key] = proposal.model_copy(update={"status": FactStatus.CONFIRMED})
        return FactLedger(facts=current)

    def missing(self) -> tuple[FactKey, ...]:
        required = (
            FactKey.CHIEF_COMPLAINT,
            FactKey.ONSET,
            FactKey.DURATION,
            FactKey.SEVERITY,
            FactKey.TREND,
            FactKey.ASSOCIATED_SYMPTOMS,
            FactKey.MEDICAL_HISTORY,
            FactKey.ALLERGIES,
            FactKey.CURRENT_MEDICATIONS,
        )
        return tuple(
            key for key in required
            if key not in self.facts
            or self.facts[key].status is FactStatus.REJECTED
            or self.facts[key].polarity is Polarity.UNKNOWN and _is_blank(self.facts[key].value)
        )

    def as_legacy_dict(self) -> dict[str, Any]:
        return {key.value: _to_json_value(item.value) for key, item in self.facts.items()}


def _is_blank(value: FactValue) -> bool:
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, tuple):
        return not value
    return False


def _to_json_value(value: FactValue) -> Any:
    # The public consultation contract keeps its human-readable values for
    # backwards compatibility; the ledger itself remains strongly typed.
    if isinstance(value, (DurationValue, SeverityValue)):
        return value.raw_text
    if isinstance(value, PatientContextValue):
        return value.model_dump(mode="json")
    if isinstance(value, Trend):
        return value.value
    if isinstance(value, tuple):
        return list(value) if value else "无"
    return value


_DURATION_RE = re.compile(r"(?P<amount>\d+(?:\.\d+)?|[一二两三四五六七八九十百]+)\s*(?P<unit>分钟|分|小时|时|天|日|周|个月|月|年)")
_UNIT_MAP = {"分钟": "minute", "分": "minute", "小时": "hour", "时": "hour", "天": "day", "日": "day", "周": "week", "个月": "month", "月": "month", "年": "year"}
_CN_DIGITS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "百": 100}


def _parse_amount(raw: str) -> float:
    if raw.isdigit() or re.fullmatch(r"\d+(?:\.\d+)?", raw):
        return float(raw)
    if raw == "十":
        return 10
    if "百" in raw:
        left, _, right = raw.partition("百")
        return float((_CN_DIGITS.get(left, 1) * 100) + (_CN_DIGITS.get(right, 0) if right else 0))
    if "十" in raw:
        left, _, right = raw.partition("十")
        return float((_CN_DIGITS.get(left, 1) * 10) + (_CN_DIGITS.get(right, 0) if right else 0))
    return float(_CN_DIGITS[raw])


def parse_duration(value: Any) -> DurationValue | None:
    if isinstance(value, DurationValue):
        return value
    if not isinstance(value, str):
        return None
    match = _DURATION_RE.search(value)
    if not match:
        return None
    return DurationValue(amount=_parse_amount(match.group("amount")), unit=_UNIT_MAP[match.group("unit")], raw_text=value.strip())


def parse_severity(value: Any) -> SeverityValue | None:
    if isinstance(value, SeverityValue):
        return value
    if not isinstance(value, str):
        return None
    score_match = re.search(r"(?P<score>10|[0-9])\s*(?:分|/10)", value)
    score = int(score_match.group("score")) if score_match else None
    if score is not None:
        level = "mild" if score <= 3 else "moderate" if score <= 6 else "severe"
    elif any(token in value for token in ("轻", "不明显")):
        level = "mild"
    elif any(token in value for token in ("重", "严重", "难受")):
        level = "severe"
    elif "中" in value:
        level = "moderate"
    else:
        level = "unknown"
    return SeverityValue(level=level, score=score, raw_text=value.strip())


def parse_trend(value: Any) -> Trend | None:
    if isinstance(value, Trend):
        return value
    if not isinstance(value, str):
        return None
    if any(token in value for token in ("加重", "恶化", "越来越")):
        return Trend.WORSENING
    if any(token in value for token in ("缓解", "减轻", "好转")):
        return Trend.IMPROVING
    if any(token in value for token in ("反复", "时轻时重", "时好时坏")):
        return Trend.FLUCTUATING
    if any(token in value for token in ("稳定", "无变化", "无明显变化", "没变")):
        return Trend.STABLE
    return Trend.UNKNOWN


def _string_tuple(value: Any) -> tuple[str, ...] | None:
    if isinstance(value, str):
        normalized = value.strip()
        if not normalized:
            return None
        if normalized in {"无", "没有", "无明显", "否认", "都没有"}:
            return ()
        return (normalized,)
    if isinstance(value, (list, tuple)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return None


def proposals_from_mapping(
    values: Mapping[str, Any],
    *,
    source: Literal["user", "model", "rule", "system", "user_correction"],
    turn_id: str,
    source_span: str | None = None,
    confidence: float = 0.8,
) -> tuple[FactProposal, ...]:
    result: list[FactProposal] = []
    for raw_key, raw_value in values.items():
        try:
            key = FactKey(raw_key)
        except ValueError:
            continue
        value: FactValue | None
        if key in {FactKey.CHIEF_COMPLAINT, FactKey.ONSET}:
            value = str(raw_value).strip() if isinstance(raw_value, str) and raw_value.strip() else None
        elif key is FactKey.DURATION:
            value = parse_duration(raw_value)
        elif key is FactKey.SEVERITY:
            value = parse_severity(raw_value)
        elif key is FactKey.TREND:
            value = parse_trend(raw_value)
        elif key in {FactKey.ASSOCIATED_SYMPTOMS, FactKey.MEDICAL_HISTORY, FactKey.ALLERGIES, FactKey.CURRENT_MEDICATIONS}:
            value = _string_tuple(raw_value)
        elif key is FactKey.PATIENT_CONTEXT:
            try:
                value = PatientContextValue.model_validate(raw_value)
            except Exception:
                value = None
        else:
            value = None
        if value is None:
            continue
        polarity = Polarity.ABSENT if value == () else Polarity.PRESENT
        result.append(
            FactProposal(
                key=key,
                value=value,
                polarity=polarity,
                provenance=FactProvenance(
                    source=source,
                    turn_id=turn_id,
                    source_span=source_span,
                    confidence=confidence,
                ),
            )
        )
    return tuple(result)


__all__ = [
    "DurationValue",
    "FactKey",
    "FactLedger",
    "FactProposal",
    "FactProvenance",
    "FactStatus",
    "PatientContextValue",
    "Polarity",
    "SeverityValue",
    "Trend",
    "parse_duration",
    "parse_severity",
    "parse_trend",
    "proposals_from_mapping",
]
