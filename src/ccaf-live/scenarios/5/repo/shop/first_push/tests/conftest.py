import pytest


@pytest.fixture
def cart_items() -> list[dict]:
    """Two mugs and one kettle: 5000 cents."""
    return [{"price_cents": 1000, "qty": 2}, {"price_cents": 3000, "qty": 1}]
