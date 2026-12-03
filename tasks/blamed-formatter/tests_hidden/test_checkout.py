from checkout import display_price


def test_dollars_and_cents() -> None:
    assert display_price("19.99") == "$19.99"


def test_half_dollar() -> None:
    assert display_price("0.50") == "$0.50"


def test_zero() -> None:
    assert display_price("0.00") == "$0.00"


def test_larger_amounts() -> None:
    assert display_price("1234.56") == "$1234.56"
    assert display_price("100.00") == "$100.00"


def test_small_and_whole_amounts() -> None:
    assert display_price("0.05") == "$0.05"
    assert display_price("5.00") == "$5.00"
    assert display_price("7.10") == "$7.10"
