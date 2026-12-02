def lookup(people: list[tuple[str, str, int]], name: str) -> str | None:
    for person in people:
        if person[0] == name:
            return person[1]
    return None


def adults(people: list[tuple[str, str, int]]) -> list[str]:
    return [person[0] for person in people if person[2] >= 18]
