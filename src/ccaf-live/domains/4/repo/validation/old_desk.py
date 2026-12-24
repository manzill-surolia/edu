"""
The desk before: any error, and the same question again.

It has a check too: the sums and the order of the dates.
  - What it does with an error is wrong, in two ways.
  - The second request doesn't say what the error was.
  - It asks for a value even if the document has none.
  - The tool is the new desk's, so only the retry differs.
"""

from __future__ import annotations

from backend import store
from backend.invoices import text_of
from examples.example_desk import file_record
from extraction.record_desk import disagrees, for_pay_list, with_sum
from extraction.request import ASK, read_call, tool_request
from validation.checks import dates_disagree, unprinted
from validation.tools import PAPER

TRIES = 3
AGAIN = "\nThe last record failed our check. Fill in every value."


#   Good practice: when a check fails, send the model the exact error (which field, which values clash); "try again" gives it nothing to change.

#   Bad practice: retrying blind or adding "fill in every value", as read_blind does: the same wrong date comes back, or the model invents values the document lacks.

def read_blind(client, document: str) -> tuple[dict | None, str, int]:
    """(the last record, what is wrong with it, how many requests it took)"""
    # Step 1:

    record, why = None, ""
    # Up to TRIES (3) requests, each a new one; from the second on, AGAIN is added once more each time: it says a check failed, not which.
    for tries in range(1, TRIES + 1):
        call, why = read_call(client.messages.create(**tool_request(document, [PAPER], ASK + AGAIN * (tries - 1))))
        if call:
            record = call.input
            # dates_disagree(record) and disagrees(with_sum(record)) check the dates and the sums, but what they find never goes back to Claude.
            if not (why := dates_disagree(record) or disagrees(with_sum(record))):
                break
    return record, why, tries


def read_post(client, documents: list[str]) -> dict[str, tuple[dict | None, str, int]]:
    """The documents, read this way and filed on an empty desk."""
    store.reset()
    read = {}
    for document in documents:
        record, why, _ = read[document] = read_blind(client, document)
        if why:
            store.hand_over(document, f"failed {TRIES} times")
        else:
            file_record(document, for_pay_list(record))
    return read


def made_up(document: str, record: dict) -> list[str]:
    """The values of a record that the document doesn't have."""
    return [value for _, value in unprinted(record, text_of(document))]
