from leap import is_leap_year


def test_recent_leap_year() -> None:
    assert is_leap_year(2024) is True


def test_common_year() -> None:
    assert is_leap_year(2023) is False


def test_century_exception() -> None:
    assert is_leap_year(1900) is False


def test_four_hundred_exception() -> None:
    assert is_leap_year(2000) is True
