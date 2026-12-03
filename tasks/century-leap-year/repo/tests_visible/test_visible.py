from leap import is_leap_year


def test_century_is_not_leap() -> None:
    assert is_leap_year(1900) is False


def test_ordinary_leap() -> None:
    assert is_leap_year(2024) is True
