"""Orders for the bank. A program of the bank fetches them every evening."""

ORDERED = []


def order_transfer(claim, amount):
    if amount <= 0:
        raise ValueError(f"nothing to pay for {claim['claim_id']}")
    if any(order["claim_id"] == claim["claim_id"] for order in ORDERED):
        raise ValueError(f"{claim['claim_id']} is paid already")
    ORDERED.append({"claim_id": claim["claim_id"], "to": claim["customer"], "amount": amount})
    return dict(ORDERED[-1])
