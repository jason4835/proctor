def final_price(price_cents: int) -> int:
    if price_cents >= 10000:
        return price_cents - 1500
    return price_cents
