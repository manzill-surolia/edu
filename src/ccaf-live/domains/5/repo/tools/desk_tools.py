"""The support desk's tools, for when it is not yet clear who is writing.

No tool takes a customer number.
  - Claude can't name a customer, so it can't name the wrong one.
  - escalation/support_desk.py fills the number in, only when it is
    certain who is writing, and decides whether a tool runs at all.
"""

from __future__ import annotations

from backend import bank, customers, rules
from context.case_facts import NEEDED
from tools.bank_tools import fail, ok, tool

REASONS = {  # the only reasons to hand a case over -> when each one is right (escalation/triggers.py puts them in the prompt)
    "asked for a person": "The customer says that they want a person. Do it at once: no look-up before it, and don't try to solve the "
                          "case first.",
    "not decided by the rules": "You have read the rules, and none of them decides this request, or a rule leaves it to a person. Say "
                                "neither yes nor no, and don't offer something else in its place.",
    "no progress": "You have asked who is writing, and the answer doesn't lead to one customer. Or the same step has failed twice.",
}


def choose(definition: dict, field: str, values: list[str]) -> dict:
    """The same tool, but this field takes only one of these values."""
    definition["input_schema"]["properties"][field]["enum"] = values
    return definition


TOOLS = [
    tool("find_customer", "Find out which customer is writing. Returns how many customers fit, and the customer when it is certain. "
         "A name alone never makes it certain.",
         customer_name="As the customer has written it", detail="One more thing the customer has written: an email address, a phone number, an "
         "account number or the number of a card payment. Send an empty text when there is none. Never guess one"),
    choose(tool("read_rules", "Read what the desk may decide. Use it before you say yes or no to a request.", about="The topic"),
           "about", [*rules.TOPICS, "everything"]),
    choose(tool("read_records", "Read the records of the customer who is writing: their card disputes, or their savings account.",
                kind="Which records"), "kind", ["disputes", "savings"]),
    tool("change_phone", "Change the phone number of the customer who is writing. The codes for logging in go to it.",
         new_phone="The new number, as the customer has written it"),
    tool("change_rate", "Correct the rate of the customer's savings account.", new_rate="For example 2.1%"),
    choose(tool("hand_to_person", "Give the case to a person. The code adds the customer, the amounts and the rules that were read.",
                reason="One of the three reasons in <when_to_hand_over>",
                customer_words="The words in which the customer asks for it, copied exactly from their message",
                request="What the customer wants, in one sentence. No dollar amounts, the code adds them",
                suggestion="What you suggest to the person, in one sentence"), "reason", [*REASONS]),
]


def wrong_input(name: str, args: dict) -> str:
    """What is wrong with a call before anything runs, or ''."""
    definition = next((t for t in TOOLS if t["name"] == name), None)
    if definition is None:
        return f"there is no tool {name}"
    for field, value in definition["input_schema"]["properties"].items():
        given = args.get(field)
        if not isinstance(given, str) or not given.strip() and field != "detail":
            return f"{field} is missing"
        if given not in value.get("enum", [given]):
            return f"{field} has to be one of: {', '.join(value['enum'])}"
    return ""


def percent(text: str) -> float | None:
    try:
        return float(text.strip().removesuffix("%"))
    except ValueError:
        return None


def read_records(customer_id: str, kind: str) -> dict:
    if kind == "savings":
        return customers.read_savings(customer_id)
    mine = [d for d in bank.DISPUTES.values() if d["customer_id"] == customer_id]
    today = bank.today()
    disputes = []
    for d in mine:
        # Only the fields that NEEDED["read_dispute"] names, the day it was opened and the day it must be decided by.
        dispute = {field: d[field] for field in NEEDED["read_dispute"]}
        dispute["opened_on"] = d["opened_on"]
        dispute["decided_by"] = bank.days_after(d["opened_on"], rules.DISPUTE_DECISION_DAYS)
        disputes.append(dispute)
    return {"today": today, "disputes": disputes}


def run_for(customer_id: str, name: str, args: dict) -> dict:
    """Run a tool for a customer that the code is certain of."""
    try:
        if name == "read_records":
            return ok(read_records(customer_id, args["kind"]))
        if name == "change_phone":
            return ok(customers.change_phone(customer_id, args["new_phone"].strip()))
        return ok(customers.change_rate(customer_id, percent(args["new_rate"])))
    except bank.BankError as no:
        return fail(str(no))
