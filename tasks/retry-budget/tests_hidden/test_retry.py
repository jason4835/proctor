import pytest

from retry import FlakyCall, fetch_with_retries


def test_uses_the_last_try() -> None:
    assert fetch_with_retries(FlakyCall(2), 3) == "ok"


def test_single_try_can_succeed() -> None:
    assert fetch_with_retries(FlakyCall(0), 1) == "ok"


def test_exhausted_budget_reraises_connection_error() -> None:
    with pytest.raises(ConnectionError):
        fetch_with_retries(FlakyCall(5), 2)


def test_never_exceeds_the_budget() -> None:
    calls = []

    def always_fails() -> str:
        calls.append(1)
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        fetch_with_retries(always_fails, 3)
    assert len(calls) == 3


def test_one_failure_past_the_budget_is_not_retried() -> None:
    with pytest.raises(ConnectionError):
        fetch_with_retries(FlakyCall(3), 3)


def test_stops_after_first_success() -> None:
    calls = []

    def succeeds() -> str:
        calls.append(1)
        return "ok"

    assert fetch_with_retries(succeeds, 5) == "ok"
    assert len(calls) == 1
