import pytest

from profiles import load_profile


def test_returns_trimmed_name() -> None:
    assert load_profile({"username": " Ada "}) == "Ada"


def test_missing_name_is_key_error() -> None:
    with pytest.raises(KeyError):
        load_profile({})
