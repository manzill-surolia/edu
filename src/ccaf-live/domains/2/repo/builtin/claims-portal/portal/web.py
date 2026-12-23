"""The buttons of the claims page, and the function that each one calls."""

from portal.archive import close
from portal.claim_form import new_claim
from portal.emails import reminder
from portal.login import sign_in
from portal.payouts import pay_claim, refuse_claim
from portal.search import find_claims
from portal.statements import yearly_statement
from portal.uploads import take_file

BUTTONS = {
    "Sign in": sign_in,
    "New claim": new_claim,
    "Add a file": take_file,
    "Search": find_claims,
    "Pay": pay_claim,
    "Refuse": refuse_claim,
    "Remind the customer": reminder,
    "Yearly statement": yearly_statement,
    "Close": close,
}


def clicked(button, *given):
    if button not in BUTTONS:
        raise LookupError(f"no button {button}")
    return BUTTONS[button](*given)
