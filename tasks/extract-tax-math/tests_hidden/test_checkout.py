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
