"""Regression checks for the intended modular-monolith boundaries."""

import ast
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parents[2] / "app"


def test_business_boundary_does_not_depend_on_agent_or_mcp_implementation() -> None:
    imported_modules: list[str] = []
    for path in (APP_ROOT / "business").rglob("*.py"):
        if path.name == "map_tool_client.py":
            continue  # Its sole purpose is the traditional-service → MCP bridge.
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.append(node.module)

    assert not any(
        module.startswith(("app.agent", "app.mcp_server", "langchain"))
        for module in imported_modules
    )


def test_amap_http_provider_is_owned_by_the_mcp_boundary() -> None:
    source_files = list(APP_ROOT.rglob("*.py"))
    http_callers = [
        path.relative_to(APP_ROOT).as_posix()
        for path in source_files
        if "httpx.get(" in path.read_text(encoding="utf-8")
        and "amap" in path.read_text(encoding="utf-8").lower()
    ]

    assert http_callers == ["mcp_server/providers/amap.py"]


def test_online_rag_retrieval_does_not_write_vectors() -> None:
    source = (APP_ROOT / "agent" / "rag" / "engine.py").read_text(
        encoding="utf-8"
    )
    retrieve_body = source.split("    def retrieve(", 1)[1].split("    def index(", 1)[0]

    assert "vector_store.upsert" not in retrieve_body
