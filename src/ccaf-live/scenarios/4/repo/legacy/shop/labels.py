"""The price line printed on a parcel label."""
from shop import compat


def price_line(weight, zone):
    return "ZONE %s  %.2f" % (zone, compat.calc(weight, zone))
