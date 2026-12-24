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


def read_findings(last_message: str) -> dict:
    """The researcher's last message as data. Raises ValueError with the reason when it is not in the FORMAT."""
    # Step 5: Use structured data formats to separate content from metadata, and check them where a message arrives.
    #
    #   A sentence such as "Hale Roofing was warned for sending one invoice twice. (trade register, 2021-05-10)" mixes the fact with where it came from, and the next agent that retells it drops the brackets: the third old version's writer got the warning without its source. With the claim and its evidence in fields of their own, and the source and date in others, attribution survives being passed on.
    #
    #   Good practice: ask subagents for findings as JSON fields (claim, evidence, source, date) and check the shape in code as each arrives, so the source survives every hand-off.
    #   Bad practice: accepting findings as sentences with the source in brackets: the next agent retells the fact and drops the source, as the third old version's writer did.
    #
    #   So every researcher's prompt ends with FORMAT, JSON with claim, evidence, source, date and confidence, and code reads it the moment it arrives, refusing sentences: read_findings(last_message) does it.
    # The JSON is cut out of the last message, from its first { to its last }.
    try:
        report = json.loads(last_message[last_message.find("{"):last_message.rfind("}") + 1])
        # Each finding is rebuilt from the FIELDS alone; one that lacks a field raises KeyError.
        findings = [{field: entry[field] for field in FIELDS} for entry in report["findings"]]
    # Anything that isn't JSON in the format becomes a ValueError, which as_fields(name, last_message) sends back as an error.
    except (KeyError, TypeError, ValueError) as problem:
        raise ValueError(f"the last message is not JSON in the format asked for ({type(problem).__name__}: {problem})") from None

    texts = [(f["claim"], f["source"], f["date"] or "no date") for f in findings]
    if bad := [t for t in texts if not all(isinstance(value, str) and value for value in t)]:
        raise ValueError(f"{len(bad)} of {len(findings)} findings have no claim or no source")
    return {"findings": findings, "not_covered": report.get("not_covered") or ""}


def left_out(findings: list[dict], prompt: str) -> list[dict]:
    """The findings that a prompt doesn't carry in full: claim, source and date, word for word."""
    def there(value: str | None) -> bool:
        return not value or value in prompt or json.dumps(value)[1:-1] in prompt  # as text, or as it stands in JSON

    return [f for f in findings if not all(there(f[field]) for field in ("claim", "source", "date"))]


def traced(point: dict, findings: list[dict]) -> bool:
    """True when a point of the note names the source and the date of a finding that really came back."""
    return any((point.get("source"), point.get("date")) == (f["source"], f["date"]) for f in findings)
