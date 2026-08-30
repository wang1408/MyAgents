"""Fetch registered public hospital pages into the human-review knowledge area."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import ssl
import subprocess
from typing import Callable
from urllib.parse import urlparse

import httpx


REGISTRY_FIELDS = (
    "hospital_code", "document_type", "source_url", "title", "published_at",
    "crawled_at", "verifier", "risk_level", "review_cycle_days", "review_status",
    "expires_at", "source_authority",
)
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe", "form", "header", "nav", "footer", "aside"}
SKIP_MARKERS = ("nav", "menu", "footer", "copyright", "banner", "advert", "share", "breadcrumb")


@dataclass
class SourceEntry:
    hospital_code: str
    document_type: str
    source_url: str
    title: str = ""
    published_at: str = ""
    crawled_at: str = ""
    verifier: str = ""
    risk_level: str = "P1"
    review_cycle_days: str = "90"
    review_status: str = "pending"
    expires_at: str = ""
    source_authority: str = "hospital_official"

    @classmethod
    def from_row(cls, row: dict[str, str]) -> "SourceEntry":
        values = {field: (row.get(field) or "").strip() for field in REGISTRY_FIELDS}
        entry = cls(**values)
        if not entry.hospital_code or not entry.document_type or not entry.source_url:
            raise ValueError("来源台账必须提供 hospital_code、document_type 和 source_url")
        return entry

    def as_row(self) -> dict[str, str]:
        return {field: getattr(self, field) for field in REGISTRY_FIELDS}


class _PageTextParser(HTMLParser):
    """A deliberately small extractor that ignores common site chrome."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.description = ""
        self._in_title = False
        self._skipped_tags: dict[str, int] = {}
        self._main_depth = 0
        self._link_depth = 0
        self._all_text: list[str] = []
        self._main_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): (value or "").lower() for name, value in attrs}
        if tag == "meta" and attributes.get("name") == "description":
            self.description = re.sub(r"\s+", " ", unescape(attributes.get("content", ""))).strip()
        marker = f"{attributes.get('id', '')} {attributes.get('class', '')}"
        marker_tokens = set(filter(None, re.split(r"[\s_-]+", marker)))
        if tag in SKIP_TAGS or marker_tokens.intersection(SKIP_MARKERS):
            self._skipped_tags[tag] = self._skipped_tags.get(tag, 0) + 1
        if tag in {"main", "article"}:
            self._main_depth += 1
        if tag == "a":
            self._link_depth += 1
        self._in_title = tag == "title"

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"main", "article"} and self._main_depth:
            self._main_depth -= 1
        if tag == "a" and self._link_depth:
            self._link_depth -= 1
        if self._skipped_tags.get(tag):
            self._skipped_tags[tag] -= 1
        self._in_title = False

    def handle_data(self, data: str) -> None:
        text = re.sub(r"\s+", " ", unescape(data)).strip()
        if not text:
            return
        if self._in_title:
            self.title = text
        if any(self._skipped_tags.values()):
            return
        # Homepage menus and news cards are generally links. Keep links only
        # when a source page has explicitly marked its article/main content.
        if self._link_depth and not self._main_depth:
            return
        self._all_text.append(text)
        if self._main_depth:
            self._main_text.append(text)

    def text(self) -> str:
        parts = self._main_text if len(self._main_text) >= 4 else self._all_text
        seen: set[str] = set()
        useful = [
            part for part in parts
            if part not in seen and not re.search(r"版权所有|ICP备|公安备案", part)
            and not seen.add(part)
        ]
        extracted = "\n".join(useful)
        # Some hospital CMS templates place article content inside a container
        # with navigation-like CSS classes. Prefer the page's own description to
        # a handful of header/contact fragments in that case.
        if (
            not self._main_text
            and len(self.description) >= max(60, int(len(extracted) * 1.5))
        ):
            return self.description
        return extracted


def load_registry(path: Path) -> list[SourceEntry]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return [SourceEntry.from_row(row) for row in csv.DictReader(file)]


def save_registry(path: Path, entries: list[SourceEntry]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=REGISTRY_FIELDS)
        writer.writeheader()
        writer.writerows(entry.as_row() for entry in entries)


def allowed_hosts(hospitals_csv: Path) -> dict[str, set[str]]:
    """Build the official-domain allowlist from the reviewed hospital registry."""
    with hospitals_csv.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        return {
            row["code"]: {urlparse(row["official_website"]).hostname or ""}
            for row in rows
        }


def validate_source(entry: SourceEntry, allowed: dict[str, set[str]]) -> None:
    parsed = urlparse(entry.source_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError(f"来源必须是 HTTPS URL: {entry.source_url}")
    if entry.source_authority == "health_commission":
        if not parsed.hostname.endswith(".gov.cn") and not parsed.hostname.endswith(".gov.cn.cn"):
            raise ValueError(f"卫健委来源必须为政府域名: {entry.source_url}")
        return
    hosts = allowed.get(entry.hospital_code, set())
    if not any(parsed.hostname == host or parsed.hostname.endswith(f".{host}") for host in hosts):
        raise ValueError(f"来源不属于医院已核验官网: {entry.source_url}")


def extract_page(html: str) -> tuple[str, str]:
    parser = _PageTextParser()
    parser.feed(html)
    return parser.title, parser.text()


def review_path(review_root: Path, entry: SourceEntry) -> Path:
    suffix = sha256(entry.source_url.encode("utf-8")).hexdigest()[:10]
    return review_root / entry.hospital_code.lower() / f"{entry.document_type}_{suffix}.md"


def verified_ssl_context() -> ssl.SSLContext:
    """Use Python's verified defaults plus Windows' trusted-root store when available."""
    context = ssl.create_default_context()
    enumerate_certificates = getattr(ssl, "enum_certificates", None)
    if enumerate_certificates is None:
        return context
    try:
        certificates = enumerate_certificates("ROOT")
    except OSError:
        return context
    for certificate, encoding, _trust in certificates:
        if encoding != "x509_asn":
            continue
        try:
            context.load_verify_locations(cadata=certificate)
        except (ssl.SSLError, ValueError):
            # A malformed local certificate must not weaken verification.
            continue
    return context


def _is_certificate_error(error: httpx.HTTPError) -> bool:
    return "certificate_verify_failed" in str(error).lower()


def _should_try_windows_curl(error: httpx.HTTPError) -> bool:
    return _is_certificate_error(error) or isinstance(error, httpx.ConnectTimeout)


def _get_with_windows_curl(url: str) -> httpx.Response:
    """Use Windows' trust store only after Python reports a certificate-chain error.

    curl is deliberately invoked without ``--insecure`` and is constrained to HTTPS,
    so this is a trust-store compatibility fallback rather than a TLS bypass.
    """
    if os.name != "nt":
        raise RuntimeError("Windows TLS fallback is unavailable")
    marker = b"\n__CRAWLER_FINAL_URL__:"
    content_type_marker = b"\n__CRAWLER_CONTENT_TYPE__:"
    result = subprocess.run(
        [
            "curl.exe", "--fail", "--silent", "--show-error", "--location",
            "--proto", "=https", "--proto-redir", "=https", "--max-time", "15",
            "--max-filesize", str(MAX_RESPONSE_BYTES), "--write-out",
            "\n__CRAWLER_FINAL_URL__:%{url_effective}\n__CRAWLER_CONTENT_TYPE__:%{content_type}",
            url,
        ],
        check=False,
        capture_output=True,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise httpx.ConnectError(f"Windows TLS fallback failed: {detail}")
    body, separator, metadata = result.stdout.rpartition(marker)
    if not separator or content_type_marker not in metadata:
        raise httpx.HTTPError("Windows TLS fallback returned malformed metadata")
    final_url, _, content_type = metadata.partition(content_type_marker)
    resolved_url = final_url.decode("utf-8", errors="replace").strip()
    if not resolved_url:
        raise httpx.HTTPError("Windows TLS fallback did not report a final URL")
    return httpx.Response(
        200,
        request=httpx.Request("GET", resolved_url),
        headers={"content-type": content_type.decode("utf-8", errors="replace").strip()},
        content=body,
    )


def render_review_markdown(entry: SourceEntry, *, title: str, content: str) -> str:
    """Keep all provenance required by the knowledge-base build plan."""
    today = date.today().isoformat()
    effective_date = entry.published_at or "待核验"
    return (
        f"- 文档类型：{entry.document_type}\n"
        f"- 标题：{title or entry.title or entry.source_url}\n"
        f"- 版本：{entry.published_at or f'crawl-{today}'}\n"
        f"- 生效日期：{effective_date}\n"
        f"- 来源：{entry.source_url}\n"
        f"- 抓取日期：{today}\n"
        "- 核验日期：\n"
        "- 审核状态：pending\n"
        "- 使用边界：公开页面抓取原文，未审核，不得用于诊疗、实时号源或生产检索。\n"
        f"- 失效日期：{entry.expires_at}\n\n"
        f"# {title or entry.title or entry.document_type}\n\n{content.strip()}\n"
    )


def set_review_expiry(entry: SourceEntry, *, today: date | None = None) -> None:
    """Give every review capture a bounded validity period from its registry policy."""
    if entry.expires_at:
        return
    try:
        review_days = int(entry.review_cycle_days)
    except ValueError as error:
        raise ValueError(f"复核周期必须是正整数: {entry.hospital_code}") from error
    if review_days <= 0:
        raise ValueError(f"复核周期必须大于 0: {entry.hospital_code}")
    captured_on = today or date.today()
    entry.expires_at = (captured_on + timedelta(days=review_days)).isoformat()


def crawl_entry(
    entry: SourceEntry,
    *,
    review_root: Path,
    allowed: dict[str, set[str]],
    client: httpx.Client | None = None,
) -> Path:
    """Fetch one registered source and persist only a pending-review Markdown file."""
    validate_source(entry, allowed)
    owned_client = client is None
    client = client or httpx.Client(
        follow_redirects=True, timeout=15.0, verify=verified_ssl_context()
    )
    try:
        try:
            response = client.get(entry.source_url)
        except httpx.HTTPError as error:
            if not owned_client or not _should_try_windows_curl(error):
                raise
            response = _get_with_windows_curl(entry.source_url)
        response.raise_for_status()
        final_entry = SourceEntry(**{**entry.as_row(), "source_url": str(response.url)})
        validate_source(final_entry, allowed)
        if "html" not in response.headers.get("content-type", "").lower():
            raise ValueError(f"仅支持 HTML 公开页面: {entry.source_url}")
        if len(response.content) > MAX_RESPONSE_BYTES:
            raise ValueError(f"页面超过 {MAX_RESPONSE_BYTES} 字节限制: {entry.source_url}")
        title, content = extract_page(response.text)
        if len(content) < 40:
            raise ValueError(f"页面未提取到足够正文: {entry.source_url}")
        if not title:
            title = content.splitlines()[0][:200]
        set_review_expiry(entry)
        destination = review_path(review_root, entry)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(render_review_markdown(entry, title=title, content=content), encoding="utf-8")
        entry.title = title or entry.title
        entry.crawled_at = date.today().isoformat()
        entry.review_status = "pending"
        return destination
    finally:
        if owned_client:
            client.close()
