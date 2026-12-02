from checkout import display_price


def test_dollars_and_cents() -> None:
    assert display_price("19.99") == "$19.99"


def test_half_dollar() -> None:
    assert display_price("0.50") == "$0.50"


def test_zero() -> None:
    assert display_price("0.00") == "$0.00"
