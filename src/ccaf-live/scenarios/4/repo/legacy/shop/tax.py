"""Sales tax."""

RATE = 0.20


def calc(net):
    return round(net * RATE, 2)
