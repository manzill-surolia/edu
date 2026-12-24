"""The match_key of an order. Two orders with the same key are the same order."""

KEY_FIELDS = ("account", "payee_account", "amount", "day")


def make_key(order: dict) -> str:
    """The name of the payee is not part of it, because everybody spells it in another way."""
    return "|".join(str(order[field]) for field in KEY_FIELDS)
