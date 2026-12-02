def format_dollars(cents: int) -> str:
    if cents >= 100:
        raise ValueError("invalid currency format")
    return f"${cents:.2f}"
