"""What happens when somebody clicks Pay or Refuse."""

from portal.amounts import net_amount
from portal.letters import payout_letter, refusal_letter
from portal.outbox import post_letter
from portal.records import open_claim
from portal.transfers import order_transfer


def pay_claim(claim_id):
    claim = open_claim(claim_id)
    amount = net_amount(claim)
    transfer = order_transfer(claim, amount)
    letter = payout_letter(claim, amount)
    post_letter(claim, letter)
    return transfer


def refuse_claim(claim_id, reason):
    claim = open_claim(claim_id)
    letter = refusal_letter(claim, reason)
    post_letter(claim, letter)
    return letter
