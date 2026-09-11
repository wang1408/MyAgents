from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from app.agent.skills.loader import SkillPackage


SkillHandler = Callable[[Any], Any]


class SkillRegistry:
    """Pairs reviewed skill metadata with handlers supplied by application code."""

    def __init__(self, packages: Iterable[SkillPackage], handlers: dict[str, SkillHandler]) -> None:
        package_list = tuple(packages)
        self._packages = {package.manifest.id: package for package in package_list}
        if len(self._packages) != len(package_list):
            raise ValueError("duplicate skill id")
        unknown_handlers = set(handlers) - set(self._packages)
        if unknown_handlers:
            raise ValueError(f"handlers without manifests: {sorted(unknown_handlers)}")
        self._handlers = dict(handlers)

    def package(self, skill_id: str, *, version: str | None = None) -> SkillPackage:
        try:
            package = self._packages[skill_id]
        except KeyError as exc:
            raise KeyError(f"unknown skill: {skill_id}") from exc
        if version is not None and package.manifest.version != version:
            raise KeyError(f"skill version unavailable: {skill_id}@{version}")
        return package

    def handler(self, skill_id: str) -> SkillHandler:
        self.package(skill_id)
        try:
            return self._handlers[skill_id]
        except KeyError as exc:
            raise RuntimeError(f"skill has no registered handler: {skill_id}") from exc

    def summaries(self, allowed_ids: set[str]) -> tuple[dict[str, str], ...]:
        unknown = allowed_ids - set(self._packages)
        if unknown:
            raise KeyError(f"unknown allowed skills: {sorted(unknown)}")
        return tuple(
            {
                "id": package.manifest.id,
                "version": package.manifest.version,
                "purpose": package.manifest.purpose,
            }
            for skill_id, package in sorted(self._packages.items())
            if skill_id in allowed_ids
        )
