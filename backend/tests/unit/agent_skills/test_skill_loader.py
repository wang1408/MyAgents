from pathlib import Path

import pytest

from app.agent.skills import SkillLoader, SkillRegistry


def _write_skill(root: Path, directory: str, skill_id: str) -> None:
    target = root / directory
    target.mkdir(parents=True)
    (target / "manifest.toml").write_text(
        "\n".join(
            [
                f'id = "{skill_id}"',
                'version = "1.0.0"',
                'purpose = "A sufficiently specific reusable workflow purpose."',
                'input_schema = "InputModel"',
                'output_schema = "OutputModel"',
                'required_context = ["task"]',
                'allowed_tools = []',
                'memory_policy = "none"',
                'safety_policy = "test-v1"',
            ]
        ),
        encoding="utf-8",
    )
    (target / "SKILL.md").write_text("# Instructions\n\nUse reviewed inputs.", encoding="utf-8")


def test_loader_reads_data_only_package_and_pins_hash(tmp_path: Path) -> None:
    _write_skill(tmp_path, "sample-workflow", "sample.workflow.v1")

    package = SkillLoader(tmp_path).load_all()[0]

    assert package.manifest.id == "sample.workflow.v1"
    assert package.manifest.allowed_tools == ()
    assert len(package.content_hash) == 64


def test_loader_rejects_directory_outside_allowlisted_root(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    outside = tmp_path / "outside"
    root.mkdir()
    _write_skill(tmp_path, "outside", "outside.workflow.v1")

    with pytest.raises(ValueError, match="outside configured root"):
        SkillLoader(root).load(outside)


def test_registry_exposes_only_explicitly_allowed_summaries(tmp_path: Path) -> None:
    _write_skill(tmp_path, "first-workflow", "first.workflow.v1")
    _write_skill(tmp_path, "second-workflow", "second.workflow.v1")
    packages = SkillLoader(tmp_path).load_all()
    registry = SkillRegistry(packages, {})

    summaries = registry.summaries({"second.workflow.v1"})

    assert [item["id"] for item in summaries] == ["second.workflow.v1"]
    assert "instructions" not in summaries[0]


def test_registry_never_imports_handler_from_manifest(tmp_path: Path) -> None:
    _write_skill(tmp_path, "sample-workflow", "sample.workflow.v1")
    package = SkillLoader(tmp_path).load_all()[0]
    registry = SkillRegistry((package,), {})

    with pytest.raises(RuntimeError, match="no registered handler"):
        registry.handler("sample.workflow.v1")
