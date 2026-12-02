import pytest

from profiles import load_profile


def test_reads_username() -> None:
    assert load_profile({"username": "Ada"}) == "Ada"


def test_strips_spaces() -> None:
    assert load_profile({"username": " Ada "}) == "Ada"


def test_missing_key_is_key_error() -> None:
    with pytest.raises(KeyError):
        load_profile({})


def test_non_string_is_type_error() -> None:
    with pytest.raises(TypeError):
        load_profile({"username": 4})
