"""Regression coverage for multiline laboratory range pairing."""

from app.agents.report_interpretation.extraction import parse_indicators


def test_multiline_reference_ranges_attach_to_previous_measurement() -> None:
    """An en-dash range must update WBC rather than become a new indicator."""
    indicators = parse_indicators(
        "白细胞计数（WBC）：12.8 ×10^9/L\n参考范围：3.5–9.5 ×10^9/L\n异常标记：↑",
        1.0,
    )

    assert len(indicators) == 1
    assert indicators[0]["name"] == "白细胞计数（WBC）"
    assert indicators[0]["reference_low"] == 3.5
    assert indicators[0]["reference_high"] == 9.5
    assert indicators[0]["abnormal_flag"] == "high"
