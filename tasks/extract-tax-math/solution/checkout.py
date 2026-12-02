from tax import compute_tax


def charge(subtotal_cents: int, region: str) -> int:
    return subtotal_cents + compute_tax(subtotal_cents, region)
