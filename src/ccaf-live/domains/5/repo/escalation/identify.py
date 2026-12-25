"""What code knows of one conversation, and how it learns who is writing.

A search by name can find several customers.
  - No rule can tell which one is writing: not the oldest, not the
    most active, not the first in the list.
  - Only the customer can, with one more detail.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend import customers
from context.case_facts import CaseFacts, quiet
from tools.bank_tools import fail, ok

ASK_FOR = "the email address, the phone number, an account number or the number of a card payment"
MOST_DETAILS = 3  # wrong details in one conversation. Otherwise somebody could try one email address after the other


@dataclass
class Case:
    """One conversation. Code fills this in from what the customer wrote and from the tools' results."""
    said: list[str] = field(default_factory=list)  # the customer's own messages
    facts: CaseFacts = field(default_factory=CaseFacts)  # the disputes, with exact amounts and days (context/case_facts.py)
    customer: dict | None = None  # filled in only when it is certain
    same_name: list[str] = field(default_factory=list)  # the customers with the name that was given
    unclear: bool = False  # a customer was needed, and it wasn't certain which one
    asked: int = 0  # answers sent since then without getting further
    savings: str = ""
    rules_read: dict[str, str] = field(default_factory=dict)  # rule number -> its text
    done: list[str] = field(default_factory=list)  # what has been changed
    stopped: list[str] = field(default_factory=list)  # what the model tried and a rule did not allow
    failed: dict[str, int] = field(default_factory=dict)  # tool -> how often it did not work
    number: str = ""  # of the hand-over, once a person has the case


def wrote(case: Case, value: str) -> bool:
    """True when the customer has written exactly this. A phone number may have other spaces and dashes."""
    exact = re.compile(rf"(?<![\w.+@-]){re.escape(customers.same(value))}(?![\w@-]|\.\w)")
    digits = customers.phone_digits(value)
    for message in map(customers.same, case.said):
        if exact.search(message):
            return True
        if digits and digits in map(customers.phone_digits, re.findall(r"\+?\(?\d[\d\s().-]{6,}\d", message)):
            return True
    return False


def not_certain(count: int, message: str) -> dict:
    """What Claude gets when several customers fit, or when there is only a name."""
    result = ok({"errorCategory": "ambiguity" if count > 1 else "not_identified", "isRetryable": False, "matchCount": count,
                 "message": f"{message} Ask the customer for one more detail: {ASK_FOR}. Don't choose a customer yourself."})
    return {**result, "isError": True}


#   Good practice: when a lookup returns several matches, have the model ask the user for another detail; never let it pick one by a rule such as "the first in the list".

#   Bad practice: letting the model choose between two customers with the same name: at the old desk, "sure: 9 of 10" changed a stranger's phone number.

# identify(): finds the customer who is writing, from a name and a detail.
#   def identify(...)  makes a function with this name
#   case: Case         input: what code knows of this conversation
#   name: str          input: the name the customer wrote, "Elena Marsh"
#   detail: str        input: one more detail, such as an email address;
#                      "" when the customer gave none
#   log=quiet          where the log goes; quiet writes it nowhere
#   -> dict            returns a tool result: that one customer, or why
#                      it isn't certain
def identify(case: Case, name: str, detail: str, log=quiet) -> dict:
    # Step 2:

    # If MOST_DETAILS details have already failed in this conversation, we check no more and return fail() (get() gives 0 if none failed yet).
    if case.failed.get("find_customer", 0) >= MOST_DETAILS:
        return fail(f"{MOST_DETAILS} details did not fit, so no more are checked. Use hand_to_person: no progress.")

    # customers.search(name, detail) finds every customer with this name and, when one is given, this detail.
    fit = customers.search(name, detail)

    # Certain means that exactly one fits and a detail was given: a name alone opens no record.
    #   len(fit) == 1   True when exactly one customer fits
    #   detail.strip()  the detail without the spaces at its ends
    #   bool(...)       True when anything is left of it
    #   A and B         True only when both are
    certain = len(fit) == 1 and bool(detail.strip())

    # We log the name, the detail if any, how many customers fit and, when certain, the customer's number.
    #   ' and ' + detail.strip()      the detail, behind the name
    #   if detail.strip() else ''     nothing when no detail was given
    #   '' if len(fit) == 1 else 's'  "1 customer", but "2 customers"
    #   fit[0]['customer_id']         the first one's number, "C-2041"
    #   + (... if certain else "")    added only when it is certain
    log(f"[2] {name}{' and ' + detail.strip() if detail.strip() else ''}: {len(fit)} customer{'' if len(fit) == 1 else 's'}"
        + (f", {fit[0]['customer_id']}" if certain else ""))

    # A conversation stays with the customer it was certain of; if this search is not certain, or finds somebody else, we return fail(): they need a conversation of their own.
    #   case.customer          true when a customer is certain already
    #   not certain            this search did not lead to one customer
    #   fit[0]["customer_id"]  the number of the customer it found
    #   != case.customer[...]  true when that is somebody else
    if case.customer and (not certain or fit[0]["customer_id"] != case.customer["customer_id"]):
        return fail(f"This conversation belongs to {case.facts.customer}, and that can't change. Somebody else needs their own.")

    # Only now does code fill in case.customer, and the model gets that one customer's number, name and accounts.
    if certain:
        # We keep the customer, and set unclear back to False and the count of answers without progress to 0.
        #   a, b, c = x, y, z  fills three names at once, in this order
        #   fit[0]             for case.customer: the one customer that fits
        #   False              for case.unclear: it is certain now
        #   0                  for case.asked: the count starts again
        case.customer, case.unclear, case.asked = fit[0], False, 0

        # The customer's name and number go to the top of the facts block.
        case.facts.customer = f"{fit[0]['name']}, {fit[0]['customer_id']}"

        # We return ok() with the customer's number, name and accounts.
        return ok({"customer_id": fit[0]["customer_id"], "name": fit[0]["name"], "accounts": fit[0]["accounts"]})

    # Not certain: we mark the case unclear.
    case.unclear = True

    # A detail that was given but did not make it certain counts as one failed try.
    #   case.failed.get("find_customer", 0)  failed tries so far, 0 if none
    #   bool(detail.strip())                 True when a detail was given
    #   + bool(...)                          adds 1 for True, 0 for False
    case.failed["find_customer"] = case.failed.get("find_customer", 0) + bool(detail.strip())

    # We note the numbers of every customer with this name, for the hand-over note.
    #   customers.search(name)  everybody with this name (no detail here)
    #   for c in ...            goes through them
    #   c["customer_id"]        what goes into the new list: "C-1187"
    case.same_name = [c["customer_id"] for c in customers.search(name)]

    # Nobody fits is a valid answer, not an error (nobody has this name, or the detail belongs to somebody else), so we return ok() with matchCount 0.
    if not fit:
        return ok({"matchCount": 0, "message": f"No customer fits. Ask for {ASK_FOR}."})

    # Several customers fit, or only a name was given: not_certain() returns an error that says how many, and asks for one more detail.
    #   len(fit)                      how many customers fit: 2
    #   f"{len(fit)} customers fit."  the message: "2 customers fit."
    #   if len(fit) > 1               used when several customers fit
    #   else "A name alone ..."       used when there was only a name
    return not_certain(len(fit), f"{len(fit)} customers fit." if len(fit) > 1 else "A name alone identifies nobody.")
