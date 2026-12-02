from formatter import format_dollars
from parser import parse_cents


def display_price(token: str) -> str:
    return format_dollars(parse_cents(token))
