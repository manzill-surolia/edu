"""The yearly statement: all claims of a customer on one page."""

from portal.records import claims_of
from portal.wording import money_block


def yearly_statement(customer):
    lines = [f"Claims of {customer}"]
    for claim in claims_of(customer):
        lines += [f"{claim['claim_id']}, {claim['what']}", *money_block(claim)]
    return "\n".join(lines)
