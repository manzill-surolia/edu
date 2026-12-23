"""Short emails to customers."""

from portal import wording
from portal.records import open_claim


def reminder(claim_id):
    claim = open_claim(claim_id)
    return f"Please send us the bills for {claim_id}. What we have so far: {wording.money_text(claim)}."
