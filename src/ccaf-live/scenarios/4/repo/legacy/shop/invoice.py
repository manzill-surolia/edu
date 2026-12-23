"""Invoice totals: shipping plus tax."""
from shop import tax
from shop.compat import get_rate


def total(weight, zone):
    net = get_rate(weight, zone)
    return round(net + tax.calc(net), 2)
