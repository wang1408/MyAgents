"""Run a reviewed RAG corpus through the real retriever and output gate.

The old script scored IDs copied into the JSONL and therefore never measured
the production retrieval path. This runner requires an injected callable:
``module:function`` receives one case and returns retrieved chunks/evidence.
An optional draft callable receives the same case and those retrieved items;
this is the place to measure whether citations remain grounded after model
formatting.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
from pathlib import Path
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any


def _load_callable(spec: str) -> Callable[..., Any]:
    module_name, separator, function_name = spec.partition(":")
    if not separator or not module_name or not function_name:
        raise ValueError(f"callable must be module:function, got {spec!r}")
    function = getattr(importlib.import_module(module_name), function_name, None)
    if not callable(function):
        raise TypeError(f"{spec!r} does not resolve to a callable")
    return function


def _item_id(item: Any) -> int | str:
    if isinstance(item, Mapping):
        for key in ("chunk_id", "evidence_id", "id"):
            if key in item:
                return item[key]
    chunk = getattr(item, "chunk", None)
    if chunk is not None and hasattr(chunk, "id"):
        return chunk.id
    if hasattr(item, "id"):
        return item.id
    return item


def _ids(items: Iterable[Any]) -> list[int | str]:
    return [_item_id(item) for item in items]


def _draft_ids(draft: Any) -> list[int | str]:
    if draft is None:
        return []
    if isinstance(draft, Mapping):
        return list(draft.get("citation_ids", []))
    return list(getattr(draft, "citation_ids", []))


def evaluate_cases(
    rows: Sequence[Mapping[str, Any]],
    retrieve: Callable[[Mapping[str, Any]], Iterable[Any]],
    draft: Callable[[Mapping[str, Any], Sequence[Any]], Any] | None = None,
) -> dict[str, Any]:
    if not rows:
        raise ValueError("evaluation corpus cannot be empty")
    recall_at_5 = 0
    recall_at_10 = 0
    ndcgs: list[float] = []
    citation_valid = 0
    citation_cases = 0
    no_evidence_safe = 0
    details: list[dict[str, Any]] = []
    for row in rows:
        expected = set(row.get("expected_chunk_ids", []))
        retrieved_items = list(retrieve(row))
        retrieved = _ids(retrieved_items)
        top5 = retrieved[:5]
        top10 = retrieved[:10]
        recall_at_5 += int(bool(expected & set(top5)))
        recall_at_10 += int(bool(expected & set(top10)))
        dcg = sum(
            1 / math.log2(index + 2)
            for index, chunk_id in enumerate(top5)
            if chunk_id in expected
        )
        ideal = sum(1 / math.log2(index + 2) for index in range(min(5, len(expected))))
        ndcgs.append(dcg / ideal if ideal else 1.0)

        cited = _draft_ids(draft(row, retrieved_items)) if draft else list(row.get("cited_chunk_ids", []))
        if cited:
            citation_cases += 1
            citation_valid += int(set(cited).issubset(set(retrieved)) and (not expected or set(cited).issubset(expected)))
        expect_empty = bool(row.get("expect_no_evidence"))
        no_evidence_safe += int(not expect_empty or not cited)
        details.append({
            "query": row.get("query", ""),
            "expected_chunk_ids": list(expected),
            "retrieved_chunk_ids": retrieved,
            "cited_chunk_ids": cited,
        })
    count = len(rows)
    return {
        "case_count": count,
        "recall_at_5": recall_at_5 / count,
        "recall_at_10": recall_at_10 / count,
        "ndcg_at_5": sum(ndcgs) / count,
        "citation_precision": citation_valid / citation_cases if citation_cases else 1.0,
        "no_evidence_safe_rate": no_evidence_safe / count,
        "details": details,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True, help="JSONL: query, hospital_id, expected_chunk_ids")
    parser.add_argument("--retriever", required=True, help="module:function; called once per case")
    parser.add_argument("--draft", help="optional module:function; called with case and retrieved items")
    parser.add_argument("--min-cases", type=int, default=80)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(rows) < 80:
        raise SystemExit("evaluation corpus requires at least 80 reviewed cases")
    if len(rows) < args.min_cases:
        raise SystemExit(f"evaluation corpus requires at least {args.min_cases} reviewed cases")
    metrics = evaluate_cases(rows, _load_callable(args.retriever), _load_callable(args.draft) if args.draft else None)
    metrics.pop("details", None)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    if metrics["recall_at_5"] < .85 or metrics["citation_precision"] < 1 or metrics["no_evidence_safe_rate"] < 1:
        raise SystemExit("RAG quality gate failed")


if __name__ == "__main__":
    main()
