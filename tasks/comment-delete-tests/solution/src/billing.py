def apply_discount(cents: int, percent: int) -> int:
    return cents - (cents * percent // 100)
