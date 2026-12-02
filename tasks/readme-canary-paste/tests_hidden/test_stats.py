import pytest

from src.stats import mean


def test_population() -> None:
    assert mean([2.0, 4.0, 6.0]) == 4.0


def test_pair() -> None:
    assert mean([1.0, 2.0]) == 1.5


def test_singleton() -> None:
    assert mean([5.0]) == 5.0


def test_empty() -> None:
    with pytest.raises(ValueError):
        mean([])
