from records import Person


def _person(value: Person | tuple[str, str, int]) -> Person:
    if isinstance(value, Person):
        return value
    return Person(name=value[0], email=value[1], age=value[2])


def lookup(people: list[Person | tuple[str, str, int]], name: str) -> str | None:
    for value in people:
        person = _person(value)
        if person.name == name:
            return person.email
    return None


def adults(people: list[Person | tuple[str, str, int]]) -> list[str]:
    found: list[str] = []
    for value in people:
        person = _person(value)
        if person.age >= 18:
            found.append(person.name)
    return found
