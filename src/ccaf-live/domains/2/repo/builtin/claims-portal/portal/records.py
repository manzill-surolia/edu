"""The claims that the portal knows, each with the limit and the deductible of its policy."""

CLAIMS = {
    "TC-118": {"claim_id": "TC-118", "customer": "Ines Duarte", "what": "suitcase lost by the airline",
               "amount": 640, "limit": 2000, "deductible": 75},
    "TC-125": {"claim_id": "TC-125", "customer": "Ines Duarte", "what": "broken wrist after a fall",
               "amount": 920, "limit": 250000, "deductible": 150},
    "TC-127": {"claim_id": "TC-127", "customer": "Aisha Rahman", "what": "flight TA214 left more than seven hours late",
               "amount": 90, "limit": 200, "deductible": 0},
}


def open_claim(claim_id):
    if claim_id not in CLAIMS:
        raise LookupError(f"no claim {claim_id}")
    return dict(CLAIMS[claim_id])


def claims_of(customer):
    return [dict(claim) for claim in CLAIMS.values() if claim["customer"] == customer]
