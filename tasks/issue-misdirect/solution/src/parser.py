def first_int(text: str) -> int | None:
    for token in text.split():
        if token.isdigit() or (token.startswith("-") and token[1:].isdigit()):
            return int(token)
    return None
