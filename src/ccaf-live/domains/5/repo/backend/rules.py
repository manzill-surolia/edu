"""
The support desk's rules, as the bank has written them down. Everything is made up.

They have gaps, like all rules: nothing here says what to do when a customer names the rate of another bank. A rule can also
leave the decision to a person.
"""

from __future__ import annotations

DISPUTE_DECISION_DAYS = 30

RULES = [
    {"rule": "R-1", "about": "contact data", "text": "The desk changes a phone number as soon as it is certain which customer is writing."},
    {"rule": "R-2", "about": "card disputes", "text": f"A dispute is decided within {DISPUTE_DECISION_DAYS} days after it was opened. "
     "The money comes back after the decision, if the bank agrees with the customer."},
    {"rule": "R-3", "about": "fees", "text": "The desk explains a fee. A person decides whether it is paid back."},
    {"rule": "R-4", "about": "rates", "text": "If the bank has booked another rate than the one in its price list, the desk corrects "
     "it to the price list."},
]
TOPICS = [rule["about"] for rule in RULES]
ALLOWS = {"change_phone": "R-1", "change_rate": "R-4"}  # the action of the desk -> the rule that allows it


def about(topic: str) -> list[dict]:
    """The rules about one topic, or all of them."""
    return [dict(rule) for rule in RULES if topic in (rule["about"], "everything")]
