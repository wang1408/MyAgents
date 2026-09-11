"""Structure-aware, framework-neutral knowledge chunking."""

from __future__ import annotations

from dataclasses import dataclass
import re


TARGET_SIZE = 450
MAX_SIZE = 700
MIN_SIZE = 120
MAX_CONTEXT = 80


@dataclass(frozen=True)
class ChunkDraft:
    section: str
    parent_section: str
    content: str
    embedding_text: str


def split_knowledge_text(text: str) -> list[ChunkDraft]:
    normalized = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    drafts: list[ChunkDraft] = []
    for path, body in _sections(normalized):
        for content in _pack_blocks(_blocks(body)):
            title = path[-1] if path else "正文"
            parent = " / ".join(path) or "正文"
            drafts.append(ChunkDraft(title, parent, content, f"{parent}\n{content}"))
    return drafts or [ChunkDraft("正文", "正文", normalized, f"正文\n{normalized}")]


def _sections(text: str) -> list[tuple[list[str], str]]:
    path: list[str] = []
    result: list[tuple[list[str], str]] = []
    current: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^(#{2,3})\s+(.+?)\s*$", line)
        if match:
            if current:
                result.append((path.copy(), "\n".join(current).strip()))
                current = []
            depth, title = len(match.group(1)), match.group(2)
            path = [title] if depth == 2 else (path[:1] or ["正文"]) + [title]
        else:
            current.append(line)
    if current:
        result.append((path.copy(), "\n".join(current).strip()))
    return [(path, body) for path, body in result if body]


def _blocks(body: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []
    lines = body.splitlines()
    index = 0
    while index < len(lines):
        raw = lines[index]
        line = raw.strip()
        if not line:
            if current:
                blocks.append("\n".join(current)); current = []
            index += 1
            continue
        # A table row is not useful without its header. Preserve the header
        # with every data row so a retrieved chunk remains self-describing.
        if line.startswith("|"):
            if current:
                blocks.append("\n".join(current)); current = []
            table_rows = [line]
            index += 1
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_rows.append(lines[index].strip())
                index += 1
            if len(table_rows) == 1:
                blocks.append(table_rows[0])
            else:
                header = table_rows[0]
                for row in table_rows[1:]:
                    # Markdown separator rows carry no user-facing fact.
                    if re.fullmatch(r"\|?[\s|:-]+\|?", row):
                        continue
                    blocks.append(f"表头：{header}\n表格行：{row}")
            continue
        atomic = line.startswith(("- ", "* ")) or re.match(r"^\d+[.、]", line)
        if atomic and current:
            blocks.append("\n".join(current)); current = []
        if atomic:
            blocks.append(line)
        else:
            current.append(line)
        index += 1
    if current:
        blocks.append("\n".join(current))
    return blocks or [body]


def _pack_blocks(blocks: list[str]) -> list[str]:
    packed: list[str] = []
    current = ""
    for block in blocks:
        if len(block) > MAX_SIZE:
            if current:
                packed.append(current); current = ""
            packed.extend(_split_long_block(block))
            continue
        candidate = f"{current}\n{block}".strip()
        if current and len(candidate) > MAX_SIZE:
            packed.append(current); current = block
        else:
            current = candidate
        if len(current) >= TARGET_SIZE:
            packed.append(current); current = ""
    if current:
        if packed and len(current) < MIN_SIZE and len(packed[-1]) + len(current) + 1 <= MAX_SIZE:
            packed[-1] = f"{packed[-1]}\n{current}"
        else:
            packed.append(current)
    return packed


def _split_long_block(block: str) -> list[str]:
    result: list[str] = []
    current = ""
    for sentence in (part.strip() for part in re.split(r"(?<=[。！？；!?;])", block) if part.strip()):
        candidate = f"{current}{sentence}"
        if current and len(candidate) > MAX_SIZE:
            result.append(current)
            current = f"{current[-MAX_CONTEXT:]}{sentence}"
        else:
            current = candidate
    if current:
        result.append(current)
    return result
