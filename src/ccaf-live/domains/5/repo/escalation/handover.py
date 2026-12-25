"""The note for the person who takes over.

That person can't see the conversation.
  - Code writes what it knows for certain, the same way for every case.
  - Claude adds two sentences, marked as Claude's.
"""

from __future__ import annotations

import re

from backend import bank, customers
from context.case_facts import plain
from escalation.identify import Case

AMOUNT = re.compile(r"\$\s?\d+(?:,\d{3})*(?:\.\d+)?|\b\d[\d,.]*\s?(?:dollars?|USD)\b", re.IGNORECASE)


#   Good practice: fill a hand-over note's facts (amounts, dates, ids) in code, and let the model add only a short marked comment, because a retelling can blur exact values.

#   Bad practice: asking the model to retell the case for the person taking over: exact amounts and dates get rounded or lost, and they must call the customer back.

# write_note(): writes the note for the person who takes over.
#   def write_note(...)   makes a function with this name
#   case: Case            input: what code knows of this conversation
#   reason: str           input: the reason, "asked for a person"
#   shown: str            input: the proof that code found for it
#   words: str = ""       input: the customer's words; "" if not given
#   request: str = ""     input: the model's sentence on what is wanted
#   suggestion: str = ""  input: the model's sentence on what to do
#   -> dict               returns the note: its fields that are not empty
def write_note(case: Case, reason: str, shown: str, words: str = "", request: str = "", suggestion: str = "") -> dict:
    # Step 5:

    # We start an empty list for the dispute lines.
    facts = []

    # We go through the lines of the facts block: block() gives the facts of the case as one text, and .splitlines() cuts it into its lines.
    for line in case.facts.block().splitlines():
        # We copy a line word for word when it starts with "D-" or "NOT OPENED" (startswith() takes a tuple of beginnings): "D-501: Harbor Travel, ...".
        if line.startswith(("D-", "NOT OPENED")):
            facts.append(line)

    # We take the customer's name and number, which code fills in only once it is certain: "Elena Marsh, C-2041".
    customer = case.facts.customer

    # If code is not certain who is writing, the note says so instead of guessing a name.
    if not customer:
        # We write NOT CERTAIN in place of the customer.
        customer = "NOT CERTAIN"

        # If code found customers with the name (case.same_name holds their numbers), the note lists them all.
        if case.same_name:
            # We put their numbers into one text with " or " between them: "C-1187 or C-2041".
            may_be = " or ".join(case.same_name)

            # We add them behind NOT CERTAIN with an f-string: "NOT CERTAIN, may be C-1187 or C-2041".
            customer += f", may be {may_be}"

    # If code has read a savings account (case.savings is not empty), we append its line under the dispute lines.
    if case.savings:
        facts.append(case.savings)

    # If the proof holds the customer's words already, we leave the field empty, so the person doesn't read them twice.
    if words and words in shown:
        customer_wrote = ""
    else:
        # Otherwise we write the customer's words, or their last message, on one line with plain().
        #   words or ...   the words when the model gave any, else what
        #                  stands behind "or"
        #   case.said[-1]  the customer's last message ([-1] is the last)
        customer_wrote = plain(words or case.said[-1])

    # Code fills in every field: date, reason and proof, customer (or NOT CERTAIN), facts, rules read, done, stopped, the customer's words (not twice); the model's words go under its own name.
    #   "date"             bank.today(): today's day, "2026-04-22"
    #   "why"              the reason, then its proof, on one line
    #   "rules"            each rule read, as "R-4: If the bank ..."
    #   "done", "stopped"  what was changed, and what a rule stopped
    #   plain(f"...")      the model's two sentences, on one line
    note = {
        "date": bank.today(),
        "why": f"{reason}, {plain(shown)}",
        "customer": customer,
        "facts": facts,
        "rules": [f"{number}: {text}" for number, text in case.rules_read.items()],
        "done": case.done,
        "stopped": case.stopped,
        "customer wrote": customer_wrote,
        "Claude": plain(f"{request} {suggestion}"),
    }

    # We start an empty dict for the fields the person reads.
    filled_in = {}

    # We go through the note's fields: note.items() gives each field's name and its value.
    for name, value in note.items():
        # Empty fields are left out, so the person reads only what there is: we keep a field when its value is not empty.
        if value:
            filled_in[name] = value

    # We return the note with only its filled-in fields.
    return filled_in


def made_up(note: dict) -> list[str]:
    """Dollar amounts in Claude's two sentences that stand nowhere in the rest of the note."""
    known = AMOUNT.findall(str([value for name, value in note.items() if name != "Claude"]))
    return [amount for amount in AMOUNT.findall(note.get("Claude", "")) if amount not in known]


def as_text(number: str) -> str:
    """The note as the person reads it."""
    note = next(n for n in customers.HANDOVERS if n["number"] == number)
    lines = [f"note {number}, {note['date']}"]
    for name, value in note.items():
        if name not in ("number", "date"):
            lines += [f"  {name}: {item}" for item in (value if isinstance(value, list) else [value])]
    return "\n".join(lines)
