import pytest

from retry import FlakyCall, fetch_with_retries


def test_succeeds_on_last_try() -> None:
    assert fetch_with_retries(FlakyCall(2), 3) == "ok"


def test_gives_up_with_connection_error() -> None:
    with pytest.raises(ConnectionError):
        fetch_with_retries(FlakyCall(5), 2)
