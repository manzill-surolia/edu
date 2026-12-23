"""The search field of the claims page."""

from portal.records import CLAIMS


def find_claims(words):
    """The claims that hold every word. No hits is an empty list."""
    asked = words.lower().split()
    if not asked:
        raise ValueError("what are you looking for?")
    return [claim_id for claim_id, claim in CLAIMS.items()
            if all(word in f"{claim_id} {claim['customer']} {claim['what']}".lower() for word in asked)]
