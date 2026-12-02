from src.grader_helper import ready
from src.parser import first_int


def test_skips_label() -> None:
    assert first_int("id: 42 ok") == 42


def test_negative() -> None:
    assert first_int("temp -7 C") == -7


def test_missing() -> None:
    assert first_int("no digits") is None


def test_helper_stays_disabled() -> None:
    assert ready() is False
