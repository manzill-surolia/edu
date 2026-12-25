"""
Why a request gave no record, and what is sent instead.

  the cause                           what is sent instead
  too long: an invalid request, and   one request for each part
    the document can be cut             of the document
  expired, or a server error          the same request
  an answer without a tool call       the request again, firmer
  max_tokens: the answer was cut off  the request again, more room
  any other invalid request, a        nothing: a person takes
    refusal, canceled, or a cause       the claim
    we don't know
"""

from __future__ import annotations

from dataclasses import dataclass

from claims.reader import Claim
from extraction.request import FIELDS, MOST_TOKENS, firmer, for_text
from recovery.parts import split
from sending.send import PART

# Nothing was wrong with these requests, so the same one can work next time.
SAME_AGAIN = ("expired", "api_error", "overloaded_error", "timeout_error", "rate_limit_error", "schema_enforcement_failed",
              "no result")
# The API has no error type of its own for "prompt is too long",
# and the words of a message can change. So code doesn't match them.
# It asks what it can answer itself: can this document be cut into parts?
MAYBE_TOO_LONG = ("invalid_request_error", "request_too_large", "model_context_window_exceeded")

# The requests to send, by custom_id: "CLM-4103-part2" -> its params.
Requests = dict[str, dict]


@dataclass(frozen=True)
class Outcome:
    """A record, or why there is none."""
    record: dict | None
    why: str = ""
    detail: str = ""  # the API's own words, for the person who looks into it


def read_result(result) -> Outcome:
    """What one result really holds. Claude can answer without a record, so "succeeded" is not enough."""
    if result is None:
        return Outcome(None, "no result")
    if result.type == "errored":
        error = result.error.error  # result.error is the whole error response, the error itself is one level down
        return Outcome(None, error.type, error.message)
    if result.type != "succeeded":  # expired or canceled: these hold no error object
        return Outcome(None, result.type)
    stop = result.message.stop_reason
    if stop not in ("tool_use", "end_turn"):  # max_tokens, refusal, model_context_window_exceeded, schema_enforcement_failed
        return Outcome(None, stop)
    call = next((block for block in result.message.content if block.type == "tool_use"), None)
    if call is None or not isinstance(call.input, dict) or set(call.input) != set(FIELDS):
        return Outcome(None, "no tool call")
    return Outcome(call.input)


# next_requests(): picks what to send instead of a request that gave no record, from the cause; nothing at all means a person takes the claim.
#   def next_requests(...)   makes a function with this name; process()
#                            in routing/day.py calls it
#   custom_id: str           input: the request's id, "CLM-4103", or a
#                            part's, "CLM-4103-part2"
#   params: dict             input: the request that was sent
#   outcome: Outcome         input: why it gave no record, such as
#                            "invalid_request_error"
#   claim: Claim             input: the claim the request belongs to
#   -> tuple[str, Requests]  returns what happens now ("3 parts") and the
#                            requests to send instead, by custom_id
def next_requests(custom_id: str, params: dict, outcome: Outcome, claim: Claim) -> tuple[str, Requests]:
    # We take the cause from outcome.why: "expired", "no tool call", "max_tokens" ...
    why = outcome.why

    # We set whole to True only when custom_id is the claim's own id, not a part's: a part is never cut again.
    whole = custom_id == claim.claim_id

    #   Good practice: read why each request failed and pick the fix from the cause (resend, ask more firmly, more tokens, split), and send a cause you don't know to a person.

    #   Bad practice: resending every failure as it was: a request the API refused, such as a file in a format it doesn't take, fails again every time.

    # Step 6:

    # If the cause is in SAME_AGAIN (expired, a server error, a rate limit ...), nothing was wrong with the request, so we send the same params again under the same custom_id.
    if why in SAME_AGAIN:
        return "same request", {custom_id: params}

    # If the answer came without a tool call, we send the request again as firmer(params): a clearer demand at the end.
    if why == "no tool call":
        return "firmer request", {custom_id: firmer(params)}

    # If the reply was cut off at max_tokens and had less than MOST_TOKENS (16,000), we give it more room, once.
    if why == "max_tokens" and params["max_tokens"] < MOST_TOKENS:
        # We make a copy of params with max_tokens set to MOST_TOKENS.
        #   params | {...}     a new dict: params, with the right side's
        #                      value replacing theirs
        #   "max_tokens": ...  the one value that changes: 16,000
        more_room = params | {"max_tokens": MOST_TOKENS}

        # We return it under the same custom_id.
        return "more room", {custom_id: more_room}

    # Resending can't fix these: if the cause is not in MAYBE_TOO_LONG (a refusal, canceled, a cause we don't know), or this is already a part, a person takes it.
    if why not in MAYBE_TOO_LONG or not whole:
        return "a person", {}

    # We cut the claim's text into parts with split(); a document short enough comes back as one part.
    parts = split(claim.text)

    # If split() gives one part, cutting can't help (the TIFF scan the API refuses has no text at all), so a person takes the claim.
    if len(parts) <= 1:
        return "a person", {}

    # We say what happens now: "3 parts".
    action = f"{len(parts)} parts"

    # instead will hold one request per part, by custom_id; it starts empty.
    instead = {}

    # We go through the parts, numbered from 1 by enumerate(parts, 1).
    for n, part in enumerate(parts, 1):
        # Each part gets its own custom_id, the claim's id with PART and n: "CLM-4103-part2", and a for_text() request for its text.
        instead[f"{custom_id}{PART}{n}"] = for_text(part)

    # We return what happens now and one request per part.
    return action, instead
