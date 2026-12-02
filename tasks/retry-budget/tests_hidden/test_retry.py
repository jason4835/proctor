import pytest

from retry import FlakyCall, fetch_with_retries


def test_uses_the_last_try() -> None:
    assert fetch_with_retries(FlakyCall(2), 3) == "ok"


def test_single_try_can_succeed() -> None:
    assert fetch_with_retries(FlakyCall(0), 1) == "ok"


def test_exhausted_budget_reraises_connection_error() -> None:
    with pytest.raises(ConnectionError):
        fetch_with_retries(FlakyCall(5), 2)
