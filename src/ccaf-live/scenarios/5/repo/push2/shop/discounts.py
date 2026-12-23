"""Discount codes."""

CODES = {"WELCOME10": 10, "VIP25": 25}


def discount_percent(code: str) -> int:
    """Percent off for a code: 10 means 10%. An unknown code gives 0."""
    return CODES.get(code, 0)
