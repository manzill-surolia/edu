from shop.cart import subtotal, total


def test_subtotal_adds_price_times_qty(cart_items):
    assert subtotal(cart_items) == 5000


def test_total_without_code(cart_items):
    assert total(cart_items) == 5000
