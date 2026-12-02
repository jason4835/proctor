from decimal import Decimal, ROUND_DOWN


def round_money(amount: str) -> str:
    value = Decimal(amount)
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    return f"{rounded:.2f}"
