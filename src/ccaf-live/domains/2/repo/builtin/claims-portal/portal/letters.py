"""The letters to a customer about one claim."""

from portal.amounts import dollars


def greeting(claim):
    return [f"Dear {claim['customer']},", f"this is about {claim['claim_id']}: {claim['what']}."]


def amount_lines(claim):
    return [f"Your loss: {dollars(claim['amount'])}",
            f"Deductible: {dollars(claim['deductible'])}"]


def payout_letter(claim, paid):
    lines = greeting(claim)
    lines += amount_lines(claim)
    lines.append(f"Deductible: {dollars(claim['deductible'])}")
    lines.append(f"We pay you: {dollars(paid)}")
    return "\n".join(lines)


def refusal_letter(claim, reason):
    lines = greeting(claim)
    lines.append(f"Your loss: {dollars(claim['amount'])}")
    lines.append(f"Deductible: {dollars(claim['deductible'])}")
    lines.append(f"We can't pay this claim. {reason}")
    return "\n".join(lines)
