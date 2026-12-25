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

    # We copy the dispute lines word for word from the facts block.
    #   case.facts.block()         the facts of the case, as one text
    #   .splitlines()              cuts the text into a list of its lines
    #   for line in ...            goes through the lines
    #   if line.startswith((...))  keeps a line that starts with "D-" or
    #                              "NOT OPENED": "D-501: Harbor Travel, ..."
    facts = [line for line in case.facts.block().splitlines() if line.startswith(("D-", "NOT OPENED"))]

    # Code fills in every field: date, reason and proof, customer (or NOT CERTAIN), facts, rules read, done, stopped, the customer's words (not twice); the model's words go under its own name.
    #   "date"             bank.today(): today's day, "2026-04-22"
    #   "why"              the reason, then its proof, on one line
    #   "customer"         the name and number; "or" takes what is behind
    #                      it when they are empty: "NOT CERTAIN", and
    #                      ", may be C-1187 or C-2041" (case.same_name)
    #   "facts"            the dispute lines; + [case.savings] adds the
    #                      savings line when there is one
    #   "rules"            each rule read, as "R-4: If the bank ..."
    #   "done", "stopped"  what was changed, and what a rule stopped
    #   "customer wrote"   "" when the proof has the words already; else
    #                      the words, or the last message: case.said[-1]
    #   plain(f"...")      the model's two sentences, on one line
    note = {
        "date": bank.today(),
        "why": f"{reason}, {plain(shown)}",
        "customer": case.facts.customer or "NOT CERTAIN" + (f", may be {' or '.join(case.same_name)}" if case.same_name else ""),
        "facts": facts + ([case.savings] if case.savings else []),
        "rules": [f"{number}: {text}" for number, text in case.rules_read.items()],
        "done": case.done,
        "stopped": case.stopped,
        "customer wrote": "" if words and words in shown else plain(words or case.said[-1]),
        "Claude": plain(f"{request} {suggestion}"),
    }

    # Empty fields are left out, so the person reads only what there is.
    #   {name: value for ...}   a short for loop that makes a dict
    #   note.items()            pairs: a field's name and its value
    #   for name, value in ...  takes each pair apart into two names
    #   if value                keeps a field only when it is not empty
    return {name: value for name, value in note.items() if value}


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
