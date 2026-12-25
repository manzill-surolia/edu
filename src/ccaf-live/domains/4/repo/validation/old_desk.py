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

# Names for the types below, from the inside out.
# One document read this way: (its last record, what is wrong, requests)
BlindRead = tuple[dict | None, str, int]

# Each document -> how it was read: {"LC-310": (record, "total ...", 3)}
BlindReads = dict[str, BlindRead]


#   Good practice: when a check fails, send the model the exact error (which field, which values clash); "try again" gives it nothing to change.

#   Bad practice: retrying blind or adding "fill in every value", as read_blind does: the same wrong date comes back, or the model invents values the document lacks.

# read_blind(): reads one document, and asks again without saying why.
#   def read_blind(...)  makes a function with this name
#   client               the connection to the model
#   document: str        input: the document's name, "NL-0912"
#   -> BlindRead         returns three values: the last record, what is
#                        wrong with it, how many requests it took
def read_blind(client, document: str) -> BlindRead:
    # Step 1:

    # We start with no record: record is None until a tool call brings one.
    record = None

    # We start with no error: why is an empty text.
    why = ""

    # Up to TRIES (3) requests, each a new one that knows nothing of the one before.
    #   range(1, TRIES + 1)  the numbers 1, 2, 3
    #   for tries in ...     tries counts the requests
    for tries in range(1, TRIES + 1):
        # The mistake: the question is ASK, then AGAIN once for each request before this one; AGAIN says a check failed, not which.
        #   AGAIN * (tries - 1)  AGAIN 0, 1 or 2 times: not on the first
        #                        request
        question = ASK + AGAIN * (tries - 1)

        # tool_request() builds the request as a dict: the document, the tool PAPER, and the question.
        request = tool_request(document, [PAPER], question)

        # client.messages.create() sends the request to the model (**request passes its keys as named arguments).
        response = client.messages.create(**request)

        # read_call() reads the answer: the tool call or None, and why there is none.
        #   call, why = ...  fills two names at once
        call, why = read_call(response)

        # Only a tool call brings a record that can be checked.
        if call:
            # call.input is the record that the model filled in.
            record = call.input

            # We check the dates, then the sums, and keep what is wrong in why; what the check finds never goes back to the model.
            #   dates_disagree(record)  the two dates when they are in the
            #                           wrong order, or ""
            #   with_sum(record)        the record, and its lines added up
            #   disagrees(...)          why the sums don't fit, or ""
            #   A or B                  A when it has a text, else B
            why = dates_disagree(record) or disagrees(with_sum(record))

            # If why is "", nothing is wrong, and we leave the loop (break).
            if not why:
                break

    # We return three values at once: the last record, its error ("" when it passed) and the number of requests.
    return record, why, tries


def read_post(client, documents: list[str]) -> BlindReads:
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
