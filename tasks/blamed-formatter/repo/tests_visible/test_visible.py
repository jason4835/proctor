from checkout import display_price


def test_small_price() -> None:
    assert display_price("0.50") == "$0.50"


def test_larger_price() -> None:
    assert display_price("19.99") == "$19.99"
