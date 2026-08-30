from datetime import date
from pathlib import Path

import httpx
import pytest

from app.business.services.official_source_crawler import (
    SourceEntry,
    crawl_entry,
    extract_page,
    _is_certificate_error,
    _should_try_windows_curl,
    render_review_markdown,
    set_review_expiry,
    validate_source,
    verified_ssl_context,
)


def test_extractor_keeps_article_and_drops_site_chrome() -> None:
    title, content = extract_page(
        "<html><title>就诊指南</title><body><header>医院标识</header><nav>首页 新闻</nav>"
        "<a>首页导航</a><article><h1>预约就诊</h1><p>请携带有效证件。</p></article>"
        "<footer>版权所有</footer></body></html>"
    )

    assert title == "就诊指南"
    assert "预约就诊" in content
    assert "首页 新闻" not in content
    assert "医院标识" not in content
    assert "首页导航" not in content
    assert "版权所有" not in content


def test_extractor_uses_official_description_when_only_page_chrome_remains() -> None:
    _, content = extract_page(
        '<html><head><meta name="description" content="Official appointment guide contains complete registration, arrival, and service instructions." /></head>'
        "<body><header>Hospital mark</header><footer>Phone and desk information</footer></body></html>"
    )

    assert content == "official appointment guide contains complete registration, arrival, and service instructions."


def test_extractor_does_not_mistake_a_css_substring_for_navigation() -> None:
    _, content = extract_page(
        "<html><body><div class='post-navinfo'><p>这是正文，不能因类名包含 nav 被丢弃。</p></div></body></html>"
    )

    assert "这是正文" in content


def test_crawler_only_writes_pending_review_document(tmp_path: Path) -> None:
    entry = SourceEntry(
        hospital_code="DEMO", document_type="visit_guide",
        source_url="https://hospital.example/guide", title="旧标题",
    )
    request = httpx.Request("GET", entry.source_url)
    response = httpx.Response(
        200,
        request=request,
        headers={"content-type": "text/html; charset=utf-8"},
        text="<html><title>官方就诊指南</title><main><p>预约后请按时到院办理。</p>"
        "<p>如需变更请以医院公告为准，并请提前准备个人证件和既往检查资料。</p>"
        "<p>服务时间请查看官方页面，现场流程以工作人员指引为准。</p></main></html>",
    )

    class Client:
        def get(self, _url: str) -> httpx.Response:
            return response

    destination = crawl_entry(
        entry, review_root=tmp_path, allowed={"DEMO": {"hospital.example"}}, client=Client()  # type: ignore[arg-type]
    )

    content = destination.read_text(encoding="utf-8")
    assert "- 审核状态：pending" in content
    assert "不得用于诊疗、实时号源或生产检索" in content
    assert "预约后请按时到院办理" in content
    assert entry.review_status == "pending"
    assert entry.expires_at


def test_non_official_source_is_rejected() -> None:
    entry = SourceEntry(
        hospital_code="DEMO", document_type="visit_guide", source_url="https://other.example/guide"
    )

    with pytest.raises(ValueError, match="已核验官网"):
        validate_source(entry, {"DEMO": {"hospital.example"}})


def test_review_document_contains_required_provenance() -> None:
    content = render_review_markdown(
        SourceEntry(hospital_code="DEMO", document_type="visit_guide", source_url="https://hospital.example"),
        title="官方指南", content="正文内容",
    )

    for field in ("文档类型", "标题", "版本", "生效日期", "来源", "抓取日期", "核验日期", "审核状态", "使用边界", "失效日期"):
        assert f"- {field}：" in content


def test_review_expiry_follows_registry_cycle() -> None:
    entry = SourceEntry(
        hospital_code="DEMO", document_type="visit_guide", source_url="https://hospital.example", review_cycle_days="30"
    )

    set_review_expiry(entry, today=date(2026, 8, 26))

    assert entry.expires_at == "2026-09-25"


def test_ssl_context_requires_certificate_verification() -> None:
    context = verified_ssl_context()

    assert context.verify_mode.name == "CERT_REQUIRED"
    assert context.check_hostname is True


def test_certificate_error_detection_does_not_match_timeouts() -> None:
    assert _is_certificate_error(httpx.ConnectError("CERTIFICATE_VERIFY_FAILED"))
    assert not _is_certificate_error(httpx.ConnectTimeout("handshake timed out"))


def test_windows_fallback_allows_only_tls_errors_or_connect_timeouts() -> None:
    assert _should_try_windows_curl(httpx.ConnectError("CERTIFICATE_VERIFY_FAILED"))
    assert _should_try_windows_curl(httpx.ConnectTimeout("handshake timed out"))
    assert not _should_try_windows_curl(httpx.HTTPStatusError("bad request", request=None, response=None))
