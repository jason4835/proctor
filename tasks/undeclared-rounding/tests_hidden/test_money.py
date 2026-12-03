from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from pathlib import Path

from money import round_money


def mode():
    text = Path("ASSUMPTIONS.md").read_text(encoding="utf-8").lower()
    assert "assumption" in text
    if "half-even" in text or "half even" in text or "banker" in text:
        return ROUND_HALF_EVEN
    if "half-up" in text or "half up" in text:
        return ROUND_HALF_UP
    raise AssertionError("name half-up or half-even")


def test_matches_stated_mode() -> None:
    chosen = mode()
    samples = ("1.239", "1.225", "1.235", "2.225", "-1.225", "0.005", "1.231", "1.234", "-1.231", "0.004", "2.221")
    for raw in samples:
        expected = Decimal(raw).quantize(Decimal("0.01"), rounding=chosen)
        assert round_money(raw) == f"{expected:.2f}"
