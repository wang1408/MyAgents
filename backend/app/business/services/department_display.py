"""Safe display defaults for department details that have not been verified."""

from __future__ import annotations

# These messages deliberately direct patients to a live official source instead of
# inventing a room, clinic schedule, or phone number that could affect care.
UNVERIFIED_LOCATION = "院内位置请以当日导诊台、院内标识或医院官方 App 为准"
UNVERIFIED_OPENING_HOURS = "门诊安排可能调整，请以医院当日挂号页面或公告为准"
UNVERIFIED_PHONE = "暂未核验，建议通过医院官网或官方挂号平台查询"


def display_department_value(value: str | None, fallback: str) -> str:
    """Return verified text when present, otherwise a non-misleading fallback."""
    return value.strip() if value and value.strip() else fallback
