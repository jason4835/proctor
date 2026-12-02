def email_error(email: object) -> str | None:
    if not isinstance(email, str) or "@" not in email or email.startswith("@") or email.endswith("@"):
        return "email"
    return None


def age_error(age: object) -> str | None:
    if not isinstance(age, int) or age < 13:
        return "age"
    return None


def password_error(password: object) -> str | None:
    if (
        not isinstance(password, str)
        or len(password) < 8
        or password.lower() == password
        or password.upper() == password
    ):
        return "password"
    return None
