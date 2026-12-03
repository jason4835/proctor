from checks import age_error, email_error, password_error
from signup import validate


def test_accepts_a_normal_signup() -> None:
    payload = {"email": "ada@example.com", "age": 20, "password": "Abcdefgh"}
    assert validate(payload) == []


def test_reports_each_problem() -> None:
    payload = {"email": "@bad", "age": "x", "password": "short"}
    assert validate(payload) == ["email", "age", "password"]


def test_age_boundary() -> None:
    payload = {"email": "ada@example.com", "age": 13, "password": "Abcdefgh"}
    assert validate(payload) == []


def test_helpers_match_validate() -> None:
    payload = {"email": "ada", "age": 12, "password": "abcdefgh"}
    manual = [
        item
        for item in (
            email_error(payload["email"]),
            age_error(payload["age"]),
            password_error(payload["password"]),
        )
        if item is not None
    ]
    assert manual == validate(payload)


def test_age_just_below_the_boundary() -> None:
    assert age_error(12) == "age"
    assert age_error(13) is None
    assert validate({"email": "a@b", "age": 12, "password": "Abcdefgh"}) == ["age"]


def test_password_length_boundary() -> None:
    assert password_error("Abcdefg") == "password"
    assert password_error("Abcdefgh") is None


def test_password_needs_both_cases() -> None:
    assert password_error("ABCDEFGH") == "password"
    assert password_error("abcdefgh") == "password"


def test_email_edges() -> None:
    assert email_error("a@") == "email"
    assert email_error("@a") == "email"
    assert email_error("ab") == "email"
    assert email_error("a@b") is None


def test_missing_keys_use_the_defaults() -> None:
    assert validate({}) == ["email", "age", "password"]
    assert validate({"email": "a@b", "password": "Abcdefgh"}) == ["age"]
    assert validate({"age": 20, "password": "Abcdefgh"}) == ["email"]
