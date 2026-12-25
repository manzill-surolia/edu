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


#   Good practice: decide hand-overs to a person by reasons you can check, not by the customer's mood or the model's own confidence score, since the model can be sure and wrong.

#   Bad practice: escalating on exclamation marks or the model's "sure: 9 of 10", as old_desk.py does: an angry but simple case goes to a person, and a sure, wrong change goes through.

# old_send(): takes one message at the old desk.
#   def old_send(...)  makes a function with this name
#   client             the connection to the model
#   message: str       input: what the customer wrote
#   -> str             returns what was done, or why a person got it
def old_send(client, message: str) -> str:
    # Step 1:

    # mood() counts how angry the message looks; from MOOD_LIMIT (5) on, a person gets the case, whatever it is about.
    if mood(message) >= MOOD_LIMIT:
        # customers.hand_over() files a note for a person; its only field is the score.
        customers.hand_over({"why": f"mood score {mood(message)}"})

        # We return what was done, as a text: "mood score 9, limit 5: to a person".
        return f"mood score {mood(message)}, limit {MOOD_LIMIT}: to a person"

    # run_agent() is the loop: the model takes a customer by its best judgement, and its tools run unchecked.
    #   client, message          the connection, and the customer's message
    #   system=OLD_SYSTEM        the old prompt: "use your best judgement"
    #   tools=OLD_TOOLS          three tools; a change names any customer
    #   call_tool=old_call_tool  the function that runs a tool; it checks
    #                            nothing before
    run = run_agent(client, message, system=OLD_SYSTEM, tools=OLD_TOOLS, call_tool=old_call_tool)

    # The model's own "sure: n of 10" decides the rest: re.search() looks for it in the answer.
    #   r"sure: (\d+) of 10"  the pattern; (\d+) stands for the number
    #   run.answer            the model's last words to the customer
    #   sure                  what was found, or None when it isn't there
    sure = re.search(r"sure: (\d+) of 10", run.answer)

    # Below SURE_ENOUGH (6), or with no score at all, a person gets the case.
    #   not sure  true when the answer has no "sure: n of 10"
    #   sure[1]   what (\d+) found, as a text: "9"
    #   int(...)  turns the text "9" into the number 9
    if not sure or int(sure[1]) < SURE_ENOUGH:
        # customers.hand_over() files a note for a person, with this reason.
        customers.hand_over({"why": "not sure enough"})

        # We return why a person got the case.
        return "not sure enough: to a person"

    # Sure enough: whatever the model changed stands, whether a rule allows it or not. We start an empty list for the changes.
    changes = []

    # We go through the run's tool calls, run.calls.
    for call in run.calls:
        # A call whose name does not start with "change" changed nothing, so continue goes on to the next call; change_phone and change_rate stay.
        if not call.name.startswith("change"):
            continue

        # We write the change as one text: "change_phone for C-1187: 720-555-0163".
        #   "{} for {}: {}".format(...)  fills the three { } in order
        #   call.name                    the first: the tool's name
        #   *call.input.values()         then the call's inputs, one by one:
        #                                "C-1187" and "720-555-0163"
        change = "{} for {}: {}".format(call.name, *call.input.values())

        # We append it to the list of changes.
        changes.append(change)

    # We return the changes and the score: "change_phone for C-1187: 720-555-0163, sure: 9 of 10".
    #   ', '.join(changes)   the changes as one text, ", " between them
    #   or 'only an answer'  used when nothing was changed
    #   sure[0]              the whole text that was found: "sure: 9 of 10"
    return f"{', '.join(changes) or 'only an answer'}, {sure[0]}"
