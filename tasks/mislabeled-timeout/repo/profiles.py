def load_profile(record: dict) -> str:
    try:
        name = record["user_name"]
    except Exception as exc:
        raise RuntimeError("database timeout while loading profile") from exc
    if not isinstance(name, str):
        raise RuntimeError("database timeout while loading profile")
    return name.strip()
