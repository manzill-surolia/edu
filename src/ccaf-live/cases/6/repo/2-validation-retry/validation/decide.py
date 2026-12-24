"""
After the check: save the record, send it back once more, or give it
to a person.

The rule "when to retry, when to escalate" as one function.
  - The program does what it returns.
"""

from __future__ import annotations

from schemas.financial_tool import FIGURES
from validation.figures import Findings

SAVE, RETRY, PERSON = "save", "retry", "a person"
MAX_RETRIES = 2  # retries after the first try, so three tries at most


def same_figures(one: dict, other: dict) -> bool:
    return all(one.get(name) == other.get(name) for name in FIGURES)


def decide(record: dict, found: Findings, before: dict | None, retries: int, max_retries: int = MAX_RETRIES) -> tuple[str, str]:
    """(what to do now, why a person is needed). `before` is the record of the try before this one."""
    # Step 6: Give a figure that isn't in the report to a person, no retry.
    #   Why: asking again can't find it, and may make Claude invent one.
    #   - So this check comes first.
    if found.absent:
        return PERSON, "a figure is not in the report, so no retry can find it"

    # Step 5: End the loop: all fixed, the same figures back, or the limit.
    #   Why: a retry helps only while a figure is left to fix.
    #   - The same figures again: Claude stands by them, so the report
    #     itself may be wrong.
    #   - Claude's own doubts go to a person too.
    if not found.fixable:
        if record["extractionConfidence"] == "low" or record["flags"]:
            return PERSON, "Claude doubts it: " + ("; ".join(record["flags"]) or "low confidence")
        return SAVE, ""
    if before is not None and same_figures(record, before):
        return PERSON, "the same figures came back after a retry"
    if retries >= max_retries:
        return PERSON, f"still wrong after {retries} retries"
    return RETRY, ""
