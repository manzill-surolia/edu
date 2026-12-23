"""The form for a new claim: is everything filled in, and does it make sense?"""

from portal.dates import read_date

FIELDS = ("customer", "what", "day", "amount")


def new_claim(given):
    missing = [field for field in FIELDS if not given.get(field)]
    if missing:
        raise ValueError(f"please fill in: {', '.join(missing)}")
    if given["amount"] < 0:
        raise ValueError("the amount can't be below zero")
    return {**given, "day": read_date(given["day"]), "state": "new"}
