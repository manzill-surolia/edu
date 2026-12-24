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

# We define read_findings(): it turns a researcher's last message into data (-> dict), and raises ValueError with the reason when it is not in the FORMAT.
def read_findings(last_message: str) -> dict:
    # Step 5:

    # We try to read the message as JSON; anything that isn't in the format raises an error.
    try:
        # We read with json.loads the text from the first "{" (find) to the last "}" (rfind), so words around the JSON don't matter.
        report = json.loads(last_message[last_message.find("{"):last_message.rfind("}") + 1])

        # We rebuild each finding from the FIELDS alone (the braces and brackets are short for loops); one that lacks a field raises KeyError.
        findings = [{field: entry[field] for field in FIELDS} for entry in report["findings"]]
    except (KeyError, TypeError, ValueError) as problem:
        # We raise one ValueError with the reason, which as_fields(name, last_message) sends back as an error (`from None` hides the first error).
        raise ValueError(f"the last message is not JSON in the format asked for ({type(problem).__name__}: {problem})") from None

    # We take each finding's claim, source and date, with "no date" for a date that is null.
    texts = [(f["claim"], f["source"], f["date"] or "no date") for f in findings]

    # If any of them is not a text or is empty (`:=` names the list as it tests it), we raise a ValueError that says how many findings have no claim or no source.
    if bad := [t for t in texts if not all(isinstance(value, str) and value for value in t)]:
        raise ValueError(f"{len(bad)} of {len(findings)} findings have no claim or no source")

    # We return the findings, and what was not covered, or an empty text.
    return {"findings": findings, "not_covered": report.get("not_covered") or ""}


def left_out(findings: list[dict], prompt: str) -> list[dict]:
    """The findings that a prompt doesn't carry in full: claim, source and date, word for word."""
    def there(value: str | None) -> bool:
        return not value or value in prompt or json.dumps(value)[1:-1] in prompt  # as text, or as it stands in JSON

    return [f for f in findings if not all(there(f[field]) for field in ("claim", "source", "date"))]


def traced(point: dict, findings: list[dict]) -> bool:
    """True when a point of the note names the source and the date of a finding that really came back."""
    return any((point.get("source"), point.get("date")) == (f["source"], f["date"]) for f in findings)
