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


def next_requests(custom_id: str, params: dict, outcome: Outcome, claim: Claim) -> tuple[str, dict[str, dict]]:
    """(what happens now, the requests to send instead by custom_id). No requests: a person takes the claim."""
    why, whole = outcome.why, custom_id == claim.claim_id  # a part is not cut again
    # Step 6: For failures: identify error type, and pick the request to send instead from that cause.
    #
    #   CLM-4105 expired and only needs the same request again, CLM-4106 answered without a tool call and needs a firmer one, CLM-4103 was too long and needs cutting, and CLM-4104 is a TIFF scan the API refuses: sent again as it is, it would fail again.
    #
    #   Good practice: read why each request failed and pick the fix from the cause (resend, ask more firmly, more tokens, split), and send a cause you don't know to a person.
    #   Bad practice: resending every failure as it was: a request the API refused, such as a file in a format it doesn't take, fails again every time.
    #
    #   So each cause gets its own fix, and a cause not on the list goes to a person: next_requests(custom_id, params, outcome, claim) returns what happens now and the requests to send instead.
    # SAME_AGAIN: expired, a server error, a rate limit or no result. Nothing was wrong with the request, so the same one is sent.
    if why in SAME_AGAIN:
        return "same request", {custom_id: params}
    # An answer without a tool call gets the request again with firmer(params): a clearer demand at the end.
    if why == "no tool call":
        return "firmer request", {custom_id: firmer(params)}
    # A reply cut off at max_tokens gets more room, up to MOST_TOKENS.
    if why == "max_tokens" and params["max_tokens"] < MOST_TOKENS:
        return "more room", {custom_id: params | {"max_tokens": MOST_TOKENS}}
    # An invalid request may be a prompt too long: a whole document that split(claim.text) can cut gets one request per part, each with its own custom_id.
    if why in MAYBE_TOO_LONG and whole and len(parts := split(claim.text)) > 1:
        return f"{len(parts)} parts", {f"{custom_id}{PART}{n}": for_text(part) for n, part in enumerate(parts, 1)}
    # Anything else, such as the TIFF scan the API refuses, goes to a person: no request is sent.
    return "a person", {}
