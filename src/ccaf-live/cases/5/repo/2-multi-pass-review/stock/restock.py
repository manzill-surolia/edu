"""What to order from the suppliers."""

from stock import alerts, levels


def shopping_list() -> dict[str, int]:
    """Units to order, so that every product is back at twice its minimum."""
    return {sku: 2 * alerts.MINIMUM[sku] - levels.on_hand(sku) for sku in alerts.running_out()}
