from src.parser import first_int


def test_leading_minus() -> None:
    assert first_int("temp -7 C") == -7


def test_no_digits() -> None:
    assert first_int("no digits") is None
