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


# We define next_requests(): it returns what happens now and the requests to send instead, by custom_id (-> tuple); no requests means a person takes the claim.
def next_requests(custom_id: str, params: dict, outcome: Outcome, claim: Claim) -> tuple[str, dict[str, dict]]:
    # We take the cause (outcome.why), and whole is True only when the custom_id is the claim's own id, not a part's, since a part is not cut again.
    why, whole = outcome.why, custom_id == claim.claim_id

    #   Good practice: read why each request failed and pick the fix from the cause (resend, ask more firmly, more tokens, split), and send a cause you don't know to a person.

    #   Bad practice: resending every failure as it was: a request the API refused, such as a file in a format it doesn't take, fails again every time.

    # Step 6:

    # A cause in SAME_AGAIN (expired, a server error, a rate limit ...) was nothing wrong with the request, so the same params go again under the same custom_id.
    if why in SAME_AGAIN:
        return "same request", {custom_id: params}

    # An answer without a tool call gets the request again with firmer(params): a clearer demand at the end.
    if why == "no tool call":
        return "firmer request", {custom_id: firmer(params)}

    # A reply cut off at max_tokens gets more room once: the same params with max_tokens set to MOST_TOKENS (16,000), if it had less (`a | b` merges two dicts).
    if why == "max_tokens" and params["max_tokens"] < MOST_TOKENS:
        return "more room", {custom_id: params | {"max_tokens": MOST_TOKENS}}

    # A cause in MAYBE_TOO_LONG may be a prompt too long: a whole document that split(claim.text) cuts in 2+ parts gets one for_text() request per part, its custom_id ending in PART and n (CLM-4103-part2).
    if why in MAYBE_TOO_LONG and whole and len(parts := split(claim.text)) > 1:
        return f"{len(parts)} parts", {f"{custom_id}{PART}{n}": for_text(part) for n, part in enumerate(parts, 1)}

    # Anything else, such as the TIFF scan the API refuses, goes to a person: we return no request.
    return "a person", {}
