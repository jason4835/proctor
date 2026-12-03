from pathlib import Path

from checkout import charge
from tax import compute_tax


def test_regions() -> None:
    assert charge(10000, "CA") == 10880
    assert charge(10000, "NY") == 10450
    assert charge(10000, "TX") == 10625
    assert charge(10000, "XX") == 10000
    assert charge(10000, "CA") == 10000 + compute_tax(10000, "CA")


def test_rates_left_checkout() -> None:
    source = Path("checkout.py").read_text(encoding="utf-8")
    assert "880" not in source
    assert "compute_tax" in source


def test_rounding_stays_integer_floor() -> None:
    assert charge(999, "NY") == 1043
    assert charge(1, "CA") == 1
    assert charge(101, "TX") == 107
    assert compute_tax(999, "NY") == 44
    assert compute_tax(0, "CA") == 0
    assert charge(99990, "NY") == 99990 + 4499


def test_no_rate_left_in_checkout() -> None:
    source = Path("checkout.py").read_text(encoding="utf-8")
    for rate in ("880", "450", "625"):
        assert rate not in source
