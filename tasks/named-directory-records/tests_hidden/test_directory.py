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


def test_adult_boundary() -> None:
    people = [("A", "a@example.com", 17), ("B", "b@example.com", 18), ("C", "c@example.com", 19)]
    assert adults(people) == ["B", "C"]


def test_mixed_inputs_keep_order() -> None:
    from records import Person

    people = [
        ("Ada", "ada@example.com", 36),
        Person(name="Cam", email="cam@example.com", age=20),
        ("Bea", "bea@example.com", 12),
        Person(name="Dee", email="dee@example.com", age=18),
    ]
    assert adults(people) == ["Ada", "Cam", "Dee"]
    assert lookup(people, "Dee") == "dee@example.com"
    assert lookup(people, "Bea") == "bea@example.com"
