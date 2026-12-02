def load_profile(record: dict) -> str:
    name = record["username"]
    if not isinstance(name, str):
        raise TypeError("username must be a string")
    return name.strip()
