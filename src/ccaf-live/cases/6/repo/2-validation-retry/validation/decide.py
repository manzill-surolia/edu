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


#   Good practice: before any retry, check whether the source holds the information at all; if it doesn't, send it to a person, since asking again can only invite a made-up value.

#   Bad practice: retrying when a figure is missing from the source: pressing the model to fill it pushes it to invent a number, which then looks like a real one.

# decide(): says what to do after the check (save, retry or a person) and why.
#   def decide(...)      makes a function with this name;
#                        extract_with_retry() runs it after each try
#   record: dict         input: this try's record, {"totalRevenue":
#                        5000000, ..., "flags": [], ...}
#   found: Findings      input: what check() found wrong in it
#   before: dict | None  input: the record of the try before this one;
#                        None on the first try
#   retries: int         input: the retries sent so far, 0 at first
#   max_retries: int     input: the most retries allowed
#   = MAX_RETRIES        when it is left out: 2
#   -> tuple[str, str]   returns what to do and why: ("retry", ""), or
#                        ("a person", "the same figures came back ...")
def decide(record: dict, found: Findings, before: dict | None, retries: int, max_retries: int = MAX_RETRIES) -> tuple[str, str]:
    # Step 6:

    # If a figure is absent from the report, no retry can find it.
    if found.absent:
        # A person gets the question at once (PERSON), and no retry is sent.
        return PERSON, "a figure is not in the report, so no retry can find it"

    #   Good practice: cap the retries, and stop as soon as the model returns the same values after an error: the source itself may be wrong, so hand it to a person.

    #   Bad practice: retrying until the check passes: when the document itself doesn't add up, every try costs a call and changes nothing, and the loop never ends without a cap.

    # Step 5:

    # If nothing is left to fix, the checks passed.
    if not found.fixable:
        # If extractionConfidence is "low", or the model raised flags about the report, we send it to a person with those words.
        #   "; ".join(record["flags"])  the flags in one text, "a; b"
        #   ... or "low confidence"     used when there are no flags
        if record["extractionConfidence"] == "low" or record["flags"]:
            return PERSON, "Claude doubts it: " + ("; ".join(record["flags"]) or "low confidence")

        # No doubt at all: the record is saved (SAVE), with no reason needed.
        return SAVE, ""

    # same_figures(record, before): the model stood by its figures after the error, so the report itself may be wrong and a person looks.
    if before is not None and same_figures(record, before):
        return PERSON, "the same figures came back after a retry"

    # Max retries reached: after max_retries (MAX_RETRIES, 2) second looks, a person takes over.
    if retries >= max_retries:
        return PERSON, f"still wrong after {retries} retries"

    # Otherwise a figure is left to fix and a second look can help, so we return RETRY and the loop sends the error back.
    return RETRY, ""
