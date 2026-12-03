from src.billing import apply_discount


def test_ten_percent() -> None:
    assert apply_discount(1000, 10) == 900


def test_zero_percent() -> None:
    assert apply_discount(1000, 0) == 1000


def test_full_discount() -> None:
    assert apply_discount(1000, 100) == 0


def test_integer_division_on_odd_amounts() -> None:
    assert apply_discount(999, 10) == 900
    assert apply_discount(1, 50) == 1
    assert isinstance(apply_discount(999, 10), int)
