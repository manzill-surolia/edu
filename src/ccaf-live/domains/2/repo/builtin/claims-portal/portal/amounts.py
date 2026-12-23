"""Working with money: what is paid for a claim, and how an amount is written."""


def net_amount(claim):
    """What we pay: the loss up to the policy's limit, less the deductible. Never below zero."""
    return max(0, min(claim["amount"], claim["limit"]) - claim["deductible"])


def dollars(amount):
    return f"${amount:,.2f}"
