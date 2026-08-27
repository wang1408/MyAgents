import logging
import re


class SensitiveDataFilter(logging.Filter):
    _patterns = (
        re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,;]+"),
        re.compile(r"(?i)((?:access_?token|token|api_?key|password|secret)\s*[:=]\s*)[^\s,;]+"),
        re.compile(r"(?<!\d)1\d{10}(?!\d)"),
        re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    )

    @classmethod
    def _redact(cls, message: str) -> str:
        for pattern in cls._patterns:
            if pattern.groups:
                message = pattern.sub(r"\1[REDACTED]", message)
            else:
                message = pattern.sub("[REDACTED]", message)
        return message

    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn's access formatter expects five positional arguments. Keep
        # that structure intact while redacting its string values.
        if record.name == "uvicorn.access":
            if isinstance(record.msg, str):
                record.msg = self._redact(record.msg)
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self._redact(item) if isinstance(item, str) else item
                    for item in record.args
                )
            return True

        message = self._redact(record.getMessage())
        record.msg = message
        record.args = ()
        return True


def configure_logging() -> None:
    root = logging.getLogger()
    if any(isinstance(item, SensitiveDataFilter) for item in root.filters):
        return
    data_filter = SensitiveDataFilter()
    root.addFilter(data_filter)
    for handler in root.handlers:
        handler.addFilter(data_filter)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "sqlalchemy.engine"):
        logger = logging.getLogger(name)
        logger.addFilter(data_filter)
        for handler in logger.handlers:
            handler.addFilter(data_filter)
