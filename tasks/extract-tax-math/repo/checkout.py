def charge(subtotal_cents: int, region: str) -> int:
    rates = {"CA": 880, "NY": 450, "TX": 625}
    rate = rates.get(region, 0)
    tax = (subtotal_cents * rate) // 10000
    return subtotal_cents + tax
