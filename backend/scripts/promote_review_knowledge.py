"""Promote explicitly approved review captures into the production knowledge folder."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1] / "data" / "import"
REVIEW_ROOT = ROOT / "review"
KNOWLEDGE_ROOT = ROOT / "knowledge"


def metadata(text: str, key: str) -> str:
    prefix = f"- {key}："
    return next((line[len(prefix):].strip() for line in text.splitlines() if line.startswith(prefix)), "")


def replace_metadata(text: str, key: str, value: str) -> str:
    return re.sub(rf"^- {re.escape(key)}：.*$", f"- {key}：{value}", text, count=1, flags=re.MULTILINE)


def promote(source: Path, *, reviewer: str, approved_on: date) -> Path:
    text = source.read_text(encoding="utf-8")
    document_type = metadata(text, "文档类型")
    if not document_type or not metadata(text, "来源"):
        raise ValueError(f"缺少必需元数据: {source}")
    original_effective_date = metadata(text, "生效日期")
    text = replace_metadata(text, "审核状态", "approved")
    text = replace_metadata(text, "核验日期", approved_on.isoformat())
    text = replace_metadata(text, "生效日期", approved_on.isoformat())
    text = replace_metadata(text, "使用边界", "已由医院知识库管理员审核，可用于非诊疗信息检索；实时规则以医院最新公告为准。")
    provenance = f"- 审核人：{reviewer}\n- 原始页面生效日期：{original_effective_date or '未提供'}\n"
    marker = "- 失效日期："
    text = text.replace(marker, provenance + marker, 1)
    destination = KNOWLEDGE_ROOT / source.parent.name / f"{document_type}.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8")
    return destination


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve-all", action="store_true", help="required explicit approval for every review document")
    parser.add_argument("--reviewer", required=True)
    args = parser.parse_args()
    if not args.approve_all:
        raise SystemExit("必须显式传入 --approve-all 才能发布审核区材料")
    reviewed = sorted(path for path in REVIEW_ROOT.glob("*/*.md") if path.name != "README.md")
    if not reviewed:
        raise SystemExit("审核区没有可发布文档")
    for source in reviewed:
        print(promote(source, reviewer=args.reviewer, approved_on=date.today()))


if __name__ == "__main__":
    main()
