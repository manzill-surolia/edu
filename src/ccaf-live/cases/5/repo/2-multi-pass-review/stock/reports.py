"""The stock list that is printed every morning."""

from stock import levels, reservations


def morning_list() -> list[str]:
    """One line per product: on the shelf, and how many of those are still free."""
    lines = [f"{'product':<10}{'shelf':>7}{'free':>7}"]
    for sku in sorted(levels.ON_HAND):
        lines.append(f"{sku:<10}{levels.on_hand(sku):>7}{reservations.free(sku):>7}")
    return lines
