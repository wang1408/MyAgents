from __future__ import annotations

import ast
from pathlib import Path


def test_core_imports_only_standard_library_and_sibling_modules() -> None:
    core_dir = Path(__file__).resolve().parents[3] / "app" / "agent" / "core"
    forbidden_roots = {"fastapi", "sqlalchemy", "langchain", "langgraph"}

    for path in core_dir.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name.split(".", 1)[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported = [node.module.split(".", 1)[0]]
            else:
                continue
            assert forbidden_roots.isdisjoint(imported), (
                f"{path.name} imports a runtime/framework dependency: {imported}"
            )
