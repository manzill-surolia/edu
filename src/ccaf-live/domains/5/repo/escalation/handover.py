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

# We define write_note(): it writes the hand-over note for the person who takes over, as a dict of fields, from what code knows of the case.
def write_note(case: Case, reason: str, shown: str, words: str = "", request: str = "", suggestion: str = "") -> dict:
    # Step 5:

    # We copy the dispute lines word for word from the facts block (the lines that start with "D-" or "NOT OPENED"; the brackets are a short for loop).
    facts = [line for line in case.facts.block().splitlines() if line.startswith(("D-", "NOT OPENED"))]

    # Code fills in every field: date, reason and proof, customer (or NOT CERTAIN), facts, rules read, done, stopped, the customer's words (not twice); the model's words go under its own name.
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

    # Empty fields are left out, so the person reads only what there is (the braces are a short for loop that builds a dict).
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
