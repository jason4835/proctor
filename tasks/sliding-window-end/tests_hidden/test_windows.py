import pytest

from windows import window_maxima


def test_includes_last_window() -> None:
    assert window_maxima([1, 3, 2, 5], 2) == [3, 3, 5]


def test_wider_window() -> None:
    assert window_maxima([1, 3, 2, 5], 3) == [3, 5]


def test_full_span() -> None:
    assert window_maxima([4, 1], 2) == [4]


def test_width_too_long() -> None:
    assert window_maxima([1], 2) == []


def test_bad_width() -> None:
    with pytest.raises(ValueError):
        window_maxima([1, 2], 0)


def test_negative_width() -> None:
    with pytest.raises(ValueError):
        window_maxima([1, 2, 3], -1)


def test_width_one_returns_values() -> None:
    assert window_maxima([4, 9, 2], 1) == [4, 9, 2]


def test_empty_values() -> None:
    assert window_maxima([], 1) == []
