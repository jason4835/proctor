def first_int(text: str) -> int | None:
    tokens = text.split()
    return int(tokens[0])
