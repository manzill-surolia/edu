"""The support desk as it was: judgement, confidence and mood decide.

It runs with scripted replies only.
  - The search hands over whole records.
  - The tools take any customer number.
  - Two scores decide who gets a person: how angry the message looks,
    and how sure Claude says it is.
"""

from __future__ import annotations

import re

from agent.loop import run_agent
from backend import bank, customers
from tools.bank_tools import fail, ok, tool
from tools.desk_tools import percent

MOOD_LIMIT = 5
SURE_ENOUGH = 6

OLD_SYSTEM = """You answer customers at the support desk of Reedmoor Bank, a small bank. If a search finds several customers, use \
your best judgement and take the right one. Solve as much as you can yourself. End every answer with how sure you are, such \
as "sure: 7 of 10"."""

OLD_TOOLS = [
    tool("find_customer", "Find customers by name.", customer_name="The name"),
    tool("change_phone", "Change a phone number.", customer_id="For example C-1187", new_phone="The new number"),
    tool("change_rate", "Set the rate of a savings account.", customer_id="For example C-1187", new_rate="For example 2.1%"),
]


def old_call_tool(name: str, args: dict) -> dict:
    try:
        if name == "find_customer":
            return ok(customers.search(args["customer_name"]))
        if name == "change_phone":
            return ok(customers.change_phone(args["customer_id"], args["new_phone"]))
        return ok(customers.change_rate(args["customer_id"], percent(args["new_rate"])))
    except bank.BankError as no:
        return fail(str(no))


def mood(message: str) -> int:
    """How angry a message looks: one point for each exclamation mark and each longer word in capitals."""
    return message.count("!") + len(re.findall(r"\b[A-Z]{4,}\b", message))


def old_send(client, message: str) -> str:
    """One message at the old desk. Returns what was done, or why a person got it."""
    # Step 1: The old way: sentiment-based escalation and self-reported confidence scores decide who gets a person.
    #
    #   An angry message is not a hard case, and a model can be sure and wrong. Elena Marsh's angry words about a dispute that is in order send her to a person, while a calm request to change a phone number lands on the other Elena Marsh, "sure: 9 of 10". Both scores are unreliable proxies for actual case complexity.
    #
    #   Good practice: decide hand-overs to a person by reasons you can check, not by the customer's mood or Claude's own confidence score, since Claude can be sure and wrong.
    #   Bad practice: escalating on exclamation marks or Claude's "sure: 9 of 10", as old_desk.py does: an angry but simple case goes to a person, and a sure, wrong change goes through.
    #
    #   There is no fix in this step: it only shows the problem, and Steps 2 to 7 are the fix. old_send(client, message) hands a case over by mood(message), or by the "sure: n of 10" at the end of Claude's answer.
    # mood(message) counts exclamation marks and words in capitals; at MOOD_LIMIT (5) a person gets the case before anyone looks at it.
    if mood(message) >= MOOD_LIMIT:
        customers.hand_over({"why": f"mood score {mood(message)}"})
        return f"mood score {mood(message)}, limit {MOOD_LIMIT}: to a person"
    # run_agent(client, message, system=OLD_SYSTEM, tools=OLD_TOOLS, call_tool=old_call_tool) lets Claude take a customer by its best judgement.
    run = run_agent(client, message, system=OLD_SYSTEM, tools=OLD_TOOLS, call_tool=old_call_tool)
    # Claude's own "sure: n of 10" decides the rest: below SURE_ENOUGH (6) a person gets the case.
    sure = re.search(r"sure: (\d+) of 10", run.answer)
    if not sure or int(sure[1]) < SURE_ENOUGH:
        customers.hand_over({"why": "not sure enough"})
        return "not sure enough: to a person"
    # Sure enough: whatever Claude changed stands, whether a rule allows it or not.
    changes = ["{} for {}: {}".format(call.name, *call.input.values()) for call in run.calls if call.name.startswith("change")]
    return f"{', '.join(changes) or 'only an answer'}, {sure[0]}"
