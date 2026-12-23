"""Nightly archive report. Runs from cron."""
from shop import tax
from shop.compat import calc as price_it


def run(parcels):
    tax.RATE = 0.175  # the archive uses the old rate (never put back)
    return round(sum(price_it(w, z) * (1 + tax.RATE) for w, z in parcels), 2)
