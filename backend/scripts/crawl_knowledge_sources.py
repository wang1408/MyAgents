"""Crawl registered official pages into the review area, never directly into RAG."""

from __future__ import annotations

import argparse
from pathlib import Path

import httpx

from app.business.services.official_source_crawler import (
    allowed_hosts,
    crawl_entry,
    load_registry,
    save_registry,
)


DATA_ROOT = Path(__file__).resolve().parents[1] / "data" / "import"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=DATA_ROOT / "source_registry.csv")
    parser.add_argument("--hospital-code")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    entries = load_registry(args.registry)
    allowed = allowed_hosts(DATA_ROOT / "hospitals.csv")
    selected = [
        entry for entry in entries
        if entry.review_status == "pending"
        and (not args.hospital_code or entry.hospital_code == args.hospital_code)
    ]
    if not selected:
        raise ValueError("没有匹配的来源台账记录")
    failures: list[str] = []
    for entry in selected:
        if args.dry_run:
            from app.business.services.official_source_crawler import validate_source
            validate_source(entry, allowed)
            print(f"validated {entry.source_url}")
        else:
            try:
                target = crawl_entry(entry, review_root=DATA_ROOT / "review", allowed=allowed)
                print(f"reviewed {target}")
            except (httpx.HTTPError, ValueError) as exc:
                failures.append(f"{entry.hospital_code}: {type(exc).__name__}")
                print(f"failed {entry.hospital_code}: {exc}")
    if not args.dry_run:
        save_registry(args.registry, entries)
    if failures:
        raise SystemExit(f"{len(failures)} 个来源未抓取，请在来源台账中复核：{'; '.join(failures)}")


if __name__ == "__main__":
    main()
