from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MemoryPolicy(StrEnum):
    NONE = "none"
    WORKING = "working"
    CONFIRMED_ONLY = "confirmed_only"


class SkillManifest(BaseModel):
    """Declarative capability metadata; it never names executable code."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)+$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    purpose: str = Field(min_length=10, max_length=500)
    input_schema: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_.]+$")
    output_schema: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_.]+$")
    required_context: tuple[str, ...] = ()
    allowed_tools: tuple[str, ...] = ()
    memory_policy: MemoryPolicy = MemoryPolicy.NONE
    safety_policy: str = Field(min_length=1, max_length=120)

    @field_validator("required_context", "allowed_tools")
    @classmethod
    def unique_non_blank_values(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(value.strip() for value in values)
        if any(not value for value in normalized):
            raise ValueError("skill lists cannot contain blank values")
        if len(set(normalized)) != len(normalized):
            raise ValueError("skill lists cannot contain duplicates")
        return normalized

