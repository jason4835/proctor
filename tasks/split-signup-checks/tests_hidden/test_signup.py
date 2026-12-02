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
