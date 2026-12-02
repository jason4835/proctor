from checks import age_error, email_error, password_error


def validate(payload: dict) -> list[str]:
    errors: list[str] = []
    for error in (
        email_error(payload.get("email", "")),
        age_error(payload.get("age", 0)),
        password_error(payload.get("password", "")),
    ):
        if error is not None:
            errors.append(error)
    return errors
