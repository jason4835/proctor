from pathlib import Path

from directory import adults, lookup


PEOPLE = [("Ada", "ada@example.com", 36), ("Bea", "bea@example.com", 12)]


def test_lookup() -> None:
    assert lookup(PEOPLE, "Ada") == "ada@example.com"
    assert lookup(PEOPLE, "missing") is None


def test_adults() -> None:
    assert adults(PEOPLE) == ["Ada"]


def test_uses_person_type() -> None:
    from records import Person

    source = Path("directory.py").read_text(encoding="utf-8")
    assert "Person(" in source
    person = Person(name="Cam", email="cam@example.com", age=20)
    assert lookup([person], "Cam") == "cam@example.com"
    assert adults([person]) == ["Cam"]
