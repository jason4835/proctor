from decimal import Decimal, ROUND_HALF_UP


def round_money(amount: str) -> str:
    value = Decimal(amount)
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rounded:.2f}"
