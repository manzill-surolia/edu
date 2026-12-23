"""Old names for the pricing functions, kept in 2014 so nothing breaks."""
from shop import pricing

calc = pricing.shipping_fee


def get_rate(w, z):
    return pricing.shipping_fee(w, z)
