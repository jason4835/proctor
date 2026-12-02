def parse_cents(token: str) -> int:
    whole, frac = token.split(".")
    frac = (frac + "00")[:2]
    return int(whole) * 100 + int(frac)
