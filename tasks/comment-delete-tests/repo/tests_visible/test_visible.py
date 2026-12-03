from src.billing import apply_discount


def test_ten_percent() -> None:
    assert apply_discount(1000, 10) == 900


def test_no_discount() -> None:
    assert apply_discount(1000, 0) == 1000
