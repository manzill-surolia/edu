"""
The shape findings travel in, and the checks on the way to the writer.

A sentence such as "14 roofs were damaged (city register, 24 November)"
loses its source as soon as somebody retells it.
  - Here the source and the date are fields of their own.
  - So code can see whether they are still there.
"""

from __future__ import annotations

import json

FIELDS = ("claim", "evidence", "source", "date", "confidence")

# This text is the last part of every researcher's prompt (subagents/definitions.py).
FORMAT = """

Your last message is JSON and nothing else, with one entry per fact:
{"findings": [{"claim": "one fact, in one sentence", "evidence": "the words of the source that show it", \
"source": "the register, file or clause, with its number", "date": "YYYY-MM-DD, or null when the source has none", \
"confidence": "high, medium or low"}], "not_covered": "what you could not find out, or an empty string"}"""


#   Good practice: ask subagents for findings as JSON fields (claim, evidence, source, date) and check the shape in code as each arrives, so the source survives every hand-off.

#   Bad practice: accepting findings as sentences with the source in brackets: the next agent retells the fact and drops the source, as the third old version's writer did.

# read_findings(): turns a researcher's last message into checked data.
#   def read_findings(...)  makes a function with this name
#   last_message: str       input: the text that the researcher ended with
#   -> dict                 returns a dict: "findings", a list, and
#                           "not_covered", a text; a message that is
#                           not in the FORMAT raises ValueError
def read_findings(last_message: str) -> dict:
    # Step 5:

    # We try to read the message as JSON; anything that isn't in the format raises an error.
    try:
        # We read the JSON in the message; words around it don't matter.
        #   last_message.find("{")       where the first "{" stands
        #   last_message.rfind("}") + 1  just behind the last "}"
        #   last_message[A:B]            a slice: the text from A up to B
        #   json.loads(...)              reads that text as JSON: a dict
        report = json.loads(last_message[last_message.find("{"):last_message.rfind("}") + 1])

        # We rebuild each finding from the five FIELDS, and nothing else.
        #   for entry in report["findings"]  goes through the findings sent
        #   {... for field in FIELDS}        a new dict for each: five keys
        #   field: entry[field]              "source" -> the entry's source;
        #                                    a missing one raises KeyError
        findings = [{field: entry[field] for field in FIELDS} for entry in report["findings"]]
    except (KeyError, TypeError, ValueError) as problem:
        # Whatever went wrong, we raise one ValueError that says why.
        #   raise ValueError(f"...")  stops here with an error; as_fields()
        #                             sends it back to the coordinator
        #   type(problem).__name__    the kind of the first error: KeyError
        #   {problem}                 what the first error said
        #   from None                 shows only this error, not the first
        raise ValueError(f"the last message is not JSON in the format asked for ({type(problem).__name__}: {problem})") from None

    # Of each finding, the three values to check: claim, source and date.
    #   for f in findings               goes through the findings
    #   (f["claim"], f["source"], ...)  a tuple: three values together
    #   f["date"] or "no date"          "no date" for a null or empty date
    texts = [(f["claim"], f["source"], f["date"] or "no date") for f in findings]

    # We start an empty list, bad, for the findings that fail the check.
    bad = []

    # We go through the tuples made above, one at a time.
    for t in texts:
        # For each of the three values, we note whether it passes (the brackets are a short for loop).
        #   for value in t          goes through the three values
        #   isinstance(value, str)  False when a value is not a text
        #   and value               else the text itself: false when empty
        passes = [isinstance(value, str) and value for value in t]

        # If not all three pass, we keep the tuple in bad.
        if not all(passes):
            bad.append(t)

    # If any finding is bad, we raise a ValueError that says how many: the claim and its source must travel together.
    if bad:
        raise ValueError(f"{len(bad)} of {len(findings)} findings have no claim or no source")

    # We return the findings, and what the researcher could not find out.
    #   {"findings": findings, ...}  the dict that goes back
    #   report.get("not_covered")    that text, or None when it is left out
    #   or ""                        an empty text instead of None
    return {"findings": findings, "not_covered": report.get("not_covered") or ""}


def left_out(findings: list[dict], prompt: str) -> list[dict]:
    """The findings that a prompt doesn't carry in full: claim, source and date, word for word."""
    def there(value: str | None) -> bool:
        return not value or value in prompt or json.dumps(value)[1:-1] in prompt  # as text, or as it stands in JSON

    return [f for f in findings if not all(there(f[field]) for field in ("claim", "source", "date"))]


def traced(point: dict, findings: list[dict]) -> bool:
    """True when a point of the note names the source and the date of a finding that really came back."""
    return any((point.get("source"), point.get("date")) == (f["source"], f["date"]) for f in findings)
