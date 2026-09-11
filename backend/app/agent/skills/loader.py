from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import tomllib

from app.agent.skills.manifest import SkillManifest


MAX_MANIFEST_BYTES = 64 * 1024
MAX_INSTRUCTIONS_BYTES = 256 * 1024


@dataclass(frozen=True)
class SkillPackage:
    manifest: SkillManifest
    instructions: str
    content_hash: str
    directory: Path


class SkillLoader:
    """Loads data-only skill packages from one configured directory."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def load_all(self) -> tuple[SkillPackage, ...]:
        if not self.root.exists():
            return ()
        packages = [self.load(directory) for directory in sorted(self.root.iterdir()) if directory.is_dir()]
        ids = [package.manifest.id for package in packages]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate skill id")
        return tuple(packages)

    def load(self, directory: Path) -> SkillPackage:
        resolved = directory.resolve()
        if self.root not in resolved.parents:
            raise ValueError("skill directory is outside configured root")
        manifest_path = resolved / "manifest.toml"
        instructions_path = resolved / "SKILL.md"
        manifest_bytes = self._read_limited(manifest_path, MAX_MANIFEST_BYTES)
        instruction_bytes = self._read_limited(instructions_path, MAX_INSTRUCTIONS_BYTES)
        manifest = SkillManifest.model_validate(tomllib.loads(manifest_bytes.decode("utf-8")))
        if manifest.id.rsplit(".", 1)[0].replace(".", "-") != resolved.name:
            raise ValueError("skill directory does not match manifest id")
        instructions = instruction_bytes.decode("utf-8").strip()
        if not instructions:
            raise ValueError("SKILL.md cannot be blank")
        digest = sha256(manifest_bytes + b"\0" + instruction_bytes).hexdigest()
        return SkillPackage(manifest, instructions, digest, resolved)

    @staticmethod
    def _read_limited(path: Path, maximum: int) -> bytes:
        if not path.is_file():
            raise ValueError(f"missing skill file: {path.name}")
        size = path.stat().st_size
        if size == 0 or size > maximum:
            raise ValueError(f"invalid skill file size: {path.name}")
        return path.read_bytes()

