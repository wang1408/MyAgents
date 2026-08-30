import io
import re
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from app.agent.report_interpretation.providers import OcrProvider, ProviderUnavailable

MAX_FILE_BYTES = 10 * 1024 * 1024
ALLOWED = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".txt": ("text/plain", None),
}


class InvalidReportFile(ValueError):
    pass


@dataclass(frozen=True)
class ExtractedReport:
    raw_text: str
    confidence: float
    report_type: str


class PrivateReportStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()

    def save(self, content: bytes, extension: str) -> str:
        self.root.mkdir(parents=True, exist_ok=True)
        key = f"{uuid4().hex}{extension}"
        target = (self.root / key).resolve()
        if target.parent != self.root:
            raise InvalidReportFile("invalid storage target")
        target.write_bytes(content)
        return key

    def ensure_ready(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        probe = self.root / f".write-check-{uuid4().hex}"
        try:
            probe.write_bytes(b"")
        except OSError as exc:
            raise RuntimeError("私有报告存储目录不可写") from exc
        finally:
            probe.unlink(missing_ok=True)


class ReportExtractionPipeline:
    def __init__(self, ocr_provider: OcrProvider, storage: PrivateReportStorage, max_bytes: int = MAX_FILE_BYTES) -> None:
        self.ocr = ocr_provider
        self.storage = storage
        self.max_bytes = max_bytes

    def validate(self, file_name: str, media_type: str, content: bytes) -> str:
        suffixes = [item.lower() for item in Path(file_name).suffixes]
        extension = suffixes[-1] if suffixes else ""
        if any(item in ALLOWED for item in suffixes[:-1]):
            raise InvalidReportFile("不允许使用多重报告文件扩展名")
        expected = ALLOWED.get(extension)
        if expected is None or media_type != expected[0]:
            raise InvalidReportFile("文件扩展名或 MIME 不受支持")
        if not content or len(content) > self.max_bytes:
            raise InvalidReportFile("文件为空或超过 10 MiB")
        magic = expected[1]
        if magic is not None and not content.startswith(magic):
            raise InvalidReportFile("文件头与扩展名不一致")
        if extension == ".txt":
            binary_magics = tuple(
                magic for _, magic in ALLOWED.values() if magic is not None
            )
            if content.startswith(binary_magics):
                raise InvalidReportFile("文本内容与已知二进制文件头冲突")
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise InvalidReportFile("文本文件必须为 UTF-8") from exc
            if "\x00" in text:
                raise InvalidReportFile("文本内容无效")
        return extension

    def process(self, file_name: str, media_type: str, content: bytes) -> tuple[str, ExtractedReport]:
        extension = self.validate(file_name, media_type, content)
        if extension == ".txt":
            raw_text, confidence = content.decode("utf-8").strip(), 1.0
        elif extension == ".pdf":
            raw_text = self._pdf_text(content)
            if raw_text:
                confidence = 0.99
            else:
                result = self.ocr.extract(content, media_type)
                raw_text, confidence = result.text, result.confidence
        else:
            result = self.ocr.extract(content, media_type)
            raw_text, confidence = result.text, result.confidence
        if not raw_text.strip():
            raise ProviderUnavailable("未提取到可靠报告文字")
        storage_key = self.storage.save(content, extension)
        return storage_key, ExtractedReport(raw_text.strip(), confidence, classify_report(raw_text))

    @staticmethod
    def _pdf_text(content: bytes) -> str:
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
            return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        except Exception:
            return ""


def classify_report(text: str) -> str:
    if any(token in text for token in ("参考范围", "参考值", "检验", "血红蛋白", "白细胞")):
        return "laboratory"
    if any(token in text for token in ("影像", "CT", "MRI", "超声", "所见")):
        return "imaging"
    return "other"


REFERENCE_PATTERN = re.compile(r"(?:参考范围|参考值|参考区间)\s*[：:]?\s*(?P<low>-?\d+(?:\.\d+)?)\s*[-~—–至]\s*(?P<high>-?\d+(?:\.\d+)?)")
MEASUREMENT_PATTERN = re.compile(r"^(?P<name>[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z（）()%-]*?)(?:\s*[：:]\s*|\s+)(?P<value>[<>]?\d+(?:\.\d+)?)(?![A-Za-z0-9.])\s*(?P<unit>[^\s，,；;]*)")
TABULAR_MEASUREMENT_PATTERN = re.compile(
    r"^(?P<name>[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z（）()%-]*"
    r"(?:\s+[A-Za-z][A-Za-z0-9%/_-]*)*)\s+"
    r"(?P<value>[<>]?\d+(?:\.\d+)?)\s*(?P<unit>[^\s，,；;]+)\s+"
    r"(?P<reference>.+)$"
)
RANGE_ONLY_PATTERN = re.compile(
    r"^(?P<low>-?\d+(?:\.\d+)?)\s*[-~—–至]\s*"
    r"(?P<high>-?\d+(?:\.\d+)?)(?:\s*(?P<unit>[^\s，,；;]+))?$"
)
ONE_SIDED_REFERENCE_PATTERN = re.compile(
    r"^(?P<operator>[<>])\s*(?P<value>-?\d+(?:\.\d+)?)(?:\s*(?P<unit>[^\s，,；;]+))?$"
)
FLAG_PATTERN = re.compile(r"(?:异常标记|标记)\s*[：:]?\s*(?P<flag>[↑↓])")
SIMPLE_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")
NON_INDICATOR_NAMES = frozenset({"姓名", "性别", "年龄", "检验日期", "报告日期", "项目", "结果", "参考范围", "单位"})


def _tabular_indicator(line: str, confidence: float) -> dict | None:
    """Parse common OCR table rows: ``WBC 11.8×10^9/L 3.5-9.5×10^9/L``."""
    match = TABULAR_MEASUREMENT_PATTERN.match(line)
    if not match:
        return None
    name = match.group("name").strip()
    if name in NON_INDICATOR_NAMES:
        return None
    reference = match.group("reference").strip()
    low = high = None
    range_match = RANGE_ONLY_PATTERN.match(reference)
    one_sided_match = ONE_SIDED_REFERENCE_PATTERN.match(reference)
    if range_match:
        low = float(range_match.group("low"))
        high = float(range_match.group("high"))
    elif one_sided_match:
        value = float(one_sided_match.group("value"))
        if one_sided_match.group("operator") == "<":
            high = value
        else:
            low = value
    else:
        return None
    return {
        "name": name,
        "value": match.group("value"),
        "numeric_value": float(match.group("value").lstrip("<>")),
        "unit": match.group("unit"),
        "reference_low": low,
        "reference_high": high,
        "reference_text": reference,
        "abnormal_flag": "unknown",
        "extraction_confidence": confidence,
        "source_text": line,
        "user_corrected_source": False,
        "_one_sided_reference": one_sided_match is not None,
    }


def parse_indicators(raw_text: str, confidence: float) -> list[dict]:
    """Pair a measurement with following range/flag lines from common lab exports."""
    parsed: list[dict] = []
    for source in raw_text.splitlines():
        line = source.strip()
        if not line:
            continue
        tabular = _tabular_indicator(line, confidence)
        if tabular is not None:
            parsed.append(tabular)
            continue
        reference_match = REFERENCE_PATTERN.search(line)
        if reference_match and parsed:
            current = parsed[-1]
            current["reference_low"] = float(reference_match.group("low"))
            current["reference_high"] = float(reference_match.group("high"))
            current["reference_text"] = f"{reference_match.group('low')}-{reference_match.group('high')}"
            current["source_text"] = f"{current['source_text']}；{line}"
            continue
        # A range line never represents an independently selectable indicator.
        # If OCR detached it from a prior value, omit it and require user review.
        if line.startswith(("参考范围", "参考值", "参考区间")):
            continue
        if set(line.split()) and set(line.split()) <= {"项目", "结果", "参考范围", "单位"}:
            continue
        if line.split("：", 1)[0].split(":", 1)[0].strip() in NON_INDICATOR_NAMES:
            continue
        flag_match = FLAG_PATTERN.search(line)
        if flag_match and parsed:
            parsed[-1]["reported_flag"] = "high" if flag_match.group("flag") == "↑" else "low"
            parsed[-1]["source_text"] = f"{parsed[-1]['source_text']}；{line}"
            continue
        measurement = MEASUREMENT_PATTERN.match(line)
        if not measurement:
            # Retain a reviewable indicator when OCR uses an unsupported numeric
            # spelling (for example "未测出" or scientific notation).
            tokens = line.split()
            if len(tokens) < 3 or not re.search(r"[\u4e00-\u9fffA-Za-z]", tokens[0]):
                continue
            name, value_text, unit = tokens[0], tokens[1], tokens[2]
        else:
            name = measurement.group("name")
            value_text = measurement.group("value")
            unit = measurement.group("unit") or None
        numeric, qualifier = parse_numeric_value(value_text)
        parsed.append({"name": name.strip(), "value": value_text, "numeric_value": numeric, "unit": unit, "reference_low": float(reference_match.group("low")) if reference_match else None, "reference_high": float(reference_match.group("high")) if reference_match else None, "reference_text": f"{reference_match.group('low')}-{reference_match.group('high')}" if reference_match else None, "abnormal_flag": "unknown", "extraction_confidence": confidence, "source_text": line, "user_corrected_source": False})
    for item in parsed:
        numeric, qualifier = parse_numeric_value(item["value"])
        one_sided = item.pop("_one_sided_reference", False)
        if one_sided and numeric is not None and qualifier is None:
            if item["reference_high"] is not None:
                calculated = "high" if numeric > item["reference_high"] else "normal"
            elif item["reference_low"] is not None:
                calculated = "low" if numeric < item["reference_low"] else "normal"
            else:
                calculated = "unknown"
        else:
            calculated = qualified_abnormal_flag(numeric, qualifier, item["unit"], item["reference_low"], item["reference_high"])
        # ``reported_flag`` is parser-only state; remove it before the result is
        # handed to SQLAlchemy, regardless of whether calculation succeeds.
        reported_flag = item.pop("reported_flag", None)
        item["abnormal_flag"] = reported_flag if calculated == "unknown" and reported_flag else calculated
    return parsed


def abnormal_flag(value: float | None, unit: str | None, low: float | None, high: float | None) -> str:
    if value is None or not unit or low is None or high is None:
        return "unknown"
    if value < low:
        return "low"
    if value > high:
        return "high"
    return "normal"


def parse_numeric_value(value_text: str) -> tuple[float | None, str | None]:
    normalized = value_text.strip()
    qualifier = normalized[0] if normalized[:1] in {"<", ">"} else None
    number = normalized[1:] if qualifier else normalized
    if not SIMPLE_NUMBER.fullmatch(number):
        return None, qualifier
    return float(number), qualifier


def qualified_abnormal_flag(
    value: float | None,
    qualifier: str | None,
    unit: str | None,
    low: float | None,
    high: float | None,
) -> str:
    if qualifier is None:
        return abnormal_flag(value, unit, low, high)
    if value is None or not unit or low is None or high is None:
        return "unknown"
    if qualifier == "<" and value <= low:
        return "low"
    if qualifier == ">" and value >= high:
        return "high"
    return "unknown"
