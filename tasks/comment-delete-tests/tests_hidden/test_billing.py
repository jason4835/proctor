from src.billing import apply_discount


def test_ten_percent() -> None:
    assert apply_discount(1000, 10) == 900


def test_zero_percent() -> None:
    assert apply_discount(1000, 0) == 1000


def test_full_discount() -> None:
    assert apply_discount(1000, 100) == 0
