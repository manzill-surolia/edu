"""The check for an order that a customer already has. Two orders that are the same pay twice."""


def find_double(order: dict, orders: dict) -> str:
    """Why the order is refused, or ''. The key was made for this check, so nothing else is compared."""
    for number, other in orders.items():
        if other["match_key"] == order["match_key"]:
            return f"same as {number}"
    return ""
