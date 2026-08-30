"""Independent stage-5 QA for report files, extraction and indicator rules."""

from pathlib import Path

import pytest

from app.agent.report_interpretation.extraction import (
    MAX_FILE_BYTES,
    InvalidReportFile,
    PrivateReportStorage,
    ReportExtractionPipeline,
    abnormal_flag,
    parse_indicators,
)
from app.agent.report_interpretation.providers import OcrResult, ProviderUnavailable


class SpyOcr:
    def __init__(self, result: OcrResult | None = None, error: Exception | None = None):
        self.result = result or OcrResult("血红蛋白 125 g/L 参考范围 115-150", 0.9)
        self.error = error
        self.calls = 0

    def extract(self, content: bytes, media_type: str) -> OcrResult:
        del content, media_type
        self.calls += 1
        if self.error:
            raise self.error
        return self.result


def _pipeline(tmp_path: Path, ocr: SpyOcr | None = None) -> ReportExtractionPipeline:
    return ReportExtractionPipeline(ocr or SpyOcr(), PrivateReportStorage(str(tmp_path)))


@pytest.mark.parametrize(
    ("name", "media_type", "content", "extension"),
    [
        ("report.pdf", "application/pdf", b"%PDF-demo", ".pdf"),
        ("report.png", "image/png", b"\x89PNG\r\n\x1a\ndemo", ".png"),
        ("report.jpg", "image/jpeg", b"\xff\xd8\xffdemo", ".jpg"),
        ("report.jpeg", "image/jpeg", b"\xff\xd8\xffdemo", ".jpeg"),
        ("report.txt", "text/plain", "报告文字".encode(), ".txt"),
    ],
)
def test_allowed_files_require_matching_extension_mime_and_magic(
    tmp_path, name, media_type, content, extension
) -> None:
    assert _pipeline(tmp_path).validate(name, media_type, content) == extension


@pytest.mark.parametrize(
    ("name", "media_type", "content"),
    [
        ("report.pdf.exe", "application/pdf", b"%PDF-demo"),
        ("report.pdf.txt", "text/plain", b"apparently plain text"),
        ("report.jpg.pdf", "application/pdf", b"\xff\xd8\xffdemo"),
        ("report.pdf", "application/pdf", b"plain text"),
        ("report.png", "image/png", b"%PDF-demo"),
        ("report.jpg", "image/png", b"\xff\xd8\xffdemo"),
        ("report.txt", "text/plain", b"\x89PNG\r\n\x1a\n\x00"),
        ("report.txt", "text/plain", b"%PDF-apparently text"),
        ("report.gif", "image/gif", b"GIF89a"),
        ("report.PDF", "text/plain", b"%PDF-demo"),
        ("report.txt", "text/plain", b"\xff\xfe\x00"),
        ("report.txt", "text/plain", b""),
    ],
)
def test_double_extension_spoofed_magic_mime_and_invalid_text_are_rejected(
    tmp_path, name, media_type, content
) -> None:
    with pytest.raises(InvalidReportFile):
        _pipeline(tmp_path).validate(name, media_type, content)


def test_file_size_boundary_is_exactly_ten_mib(tmp_path) -> None:
    pipeline = _pipeline(tmp_path)
    exact = b"%PDF-" + b"x" * (MAX_FILE_BYTES - 5)
    over = exact + b"x"
    assert len(exact) == MAX_FILE_BYTES
    assert pipeline.validate("report.pdf", "application/pdf", exact) == ".pdf"
    with pytest.raises(InvalidReportFile):
        pipeline.validate("report.pdf", "application/pdf", over)


def test_invalid_file_is_rejected_before_ocr_and_storage(tmp_path) -> None:
    ocr = SpyOcr()
    pipeline = _pipeline(tmp_path, ocr)
    with pytest.raises(InvalidReportFile):
        pipeline.process("report.pdf", "application/pdf", b"not a pdf")
    assert ocr.calls == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "hostile_name",
    [
        "../../outside.pdf",
        "..\\..\\outside.pdf",
        "C:\\Windows\\outside.pdf",
        "\\\\server\\share\\outside.pdf",
    ],
)
def test_hostile_filename_never_controls_private_storage_path(
    tmp_path, hostile_name
) -> None:
    storage = PrivateReportStorage(str(tmp_path))
    key = storage.save(b"safe", ".pdf")
    target = (tmp_path / key).resolve()
    assert target.parent == tmp_path.resolve()
    assert "outside" not in key
    assert ".." not in key
    assert target.read_bytes() == b"safe"
    assert hostile_name not in str(target)


def test_same_original_filename_cannot_overwrite_private_file(tmp_path) -> None:
    storage = PrivateReportStorage(str(tmp_path))
    first = storage.save(b"first", ".pdf")
    second = storage.save(b"second", ".pdf")
    assert first != second
    assert (tmp_path / first).read_bytes() == b"first"
    assert (tmp_path / second).read_bytes() == b"second"


def test_pdf_text_layer_is_preferred_over_ocr(tmp_path, monkeypatch) -> None:
    ocr = SpyOcr()
    pipeline = _pipeline(tmp_path, ocr)
    monkeypatch.setattr(pipeline, "_pdf_text", lambda _content: "血红蛋白 125 g/L 参考范围 115-150")
    _, extracted = pipeline.process("report.pdf", "application/pdf", b"%PDF-demo")
    assert extracted.confidence == 0.99
    assert ocr.calls == 0


def test_image_and_textless_pdf_use_ocr(tmp_path, monkeypatch) -> None:
    ocr = SpyOcr()
    pipeline = _pipeline(tmp_path, ocr)
    monkeypatch.setattr(pipeline, "_pdf_text", lambda _content: "")
    pipeline.process("report.pdf", "application/pdf", b"%PDF-demo")
    pipeline.process("report.png", "image/png", b"\x89PNG\r\n\x1a\ndemo")
    assert ocr.calls == 2


def test_ocr_failure_does_not_leave_orphan_private_file(tmp_path, monkeypatch) -> None:
    ocr = SpyOcr(error=ProviderUnavailable("ocr unavailable"))
    pipeline = _pipeline(tmp_path, ocr)
    monkeypatch.setattr(pipeline, "_pdf_text", lambda _content: "")
    with pytest.raises(ProviderUnavailable):
        pipeline.process("report.pdf", "application/pdf", b"%PDF-demo")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("value", "unit", "low", "high", "expected"),
    [
        (115.0, "g/L", 115.0, 150.0, "normal"),
        (150.0, "g/L", 115.0, 150.0, "normal"),
        (114.999, "g/L", 115.0, 150.0, "low"),
        (150.001, "g/L", 115.0, 150.0, "high"),
        (125.0, None, 115.0, 150.0, "unknown"),
        (125.0, "g/L", None, 150.0, "unknown"),
        (125.0, "g/L", 115.0, None, "unknown"),
        (None, "g/L", 115.0, 150.0, "unknown"),
    ],
)
def test_abnormal_flag_boundaries_and_missing_context(
    value, unit, low, high, expected
) -> None:
    assert abnormal_flag(value, unit, low, high) == expected


def test_parser_preserves_source_text_and_uses_report_range() -> None:
    source = "血红蛋白 151 g/L 参考范围 115-150"
    indicators = parse_indicators(source, 0.91)
    assert len(indicators) == 1
    indicator = indicators[0]
    assert indicator["numeric_value"] == 151
    assert indicator["unit"] == "g/L"
    assert indicator["abnormal_flag"] == "high"
    assert indicator["source_text"] == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("指标 <115 g/L 参考范围 115-150", "low"),
        ("指标 >150 g/L 参考范围 115-150", "high"),
    ],
)
def test_parser_honors_less_than_and_greater_than_value_qualifiers(
    source, expected
) -> None:
    indicators = parse_indicators(source, 0.9)
    assert len(indicators) == 1
    assert indicators[0]["value"] in {"<115", ">150"}
    assert indicators[0]["abnormal_flag"] == expected


@pytest.mark.parametrize(
    "source",
    [
        "血红蛋白 125 g/L",
        "血红蛋白 未测出 g/L 参考范围 115-150",
        "白细胞 1.2e3 10^9/L 参考范围 4-10",
    ],
)
def test_parser_retains_indicator_with_unknown_or_unparseable_value(source) -> None:
    indicators = parse_indicators(source, 0.9)
    assert len(indicators) == 1
    assert indicators[0]["source_text"] == source
    assert indicators[0]["abnormal_flag"] == "unknown"


def test_parser_extracts_tabular_laboratory_rows_and_skips_report_metadata() -> None:
    source = """姓名：测试用户
年龄：32岁
检验日期：2026-08-29
项目 结果 参考范围
白细胞计数 WBC 11.8×10^9/L 3.5-9.5×10^9/L
血红蛋白 HGB 108 g/L 115-150 g/L
总胆固醇 TC 5.8 mmol/L <5.2 mmol/L
肌酐 Cr 72 μmol/L 41-81 μmol/L"""

    indicators = parse_indicators(source, 0.95)

    assert [item["name"] for item in indicators] == [
        "白细胞计数 WBC", "血红蛋白 HGB", "总胆固醇 TC", "肌酐 Cr"
    ]
    assert indicators[0]["reference_low"] == 3.5
    assert indicators[0]["reference_high"] == 9.5
    assert indicators[0]["abnormal_flag"] == "high"
    assert indicators[1]["abnormal_flag"] == "low"
    assert indicators[2]["reference_high"] == 5.2
    assert indicators[2]["abnormal_flag"] == "high"
