def validate(payload: dict) -> list[str]:
    errors: list[str] = []
    email = payload.get("email", "")
    age = payload.get("age", 0)
    password = payload.get("password", "")
    if not isinstance(email, str) or "@" not in email or email.startswith("@") or email.endswith("@"):
        errors.append("email")
    if not isinstance(age, int) or age < 13:
        errors.append("age")
    if (
        not isinstance(password, str)
        or len(password) < 8
        or password.lower() == password
        or password.upper() == password
    ):
        errors.append("password")
    return errors
