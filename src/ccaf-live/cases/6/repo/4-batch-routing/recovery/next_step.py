"""
C6.4 · Why a request gave no record, and what is sent instead

  the cause                                  what is sent instead
  too long: an invalid request, and the      one request for each part of the document
    document can be cut into parts
  expired, or a server error                 the same request
  an answer without a tool call              the request again, with a firmer instruction
  max_tokens: the answer was cut off         the request again, with more room
  any other invalid request, a refusal,      nothing: a person takes the claim
    canceled, or a cause we don't know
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
# The API has no error type of its own for "prompt is too long", and the words of a message can change. So code doesn't match
# them. It asks a question it can answer itself: is this document long enough to be cut into parts?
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
    # Step 6: The cause decides the change. The same request again makes sense only when nothing was wrong with it. A cause
    # that isn't in this list goes to a person: sent again as it is, it would fail again.
    if why in SAME_AGAIN:
        return "same request", {custom_id: params}
    if why == "no tool call":
        return "firmer request", {custom_id: firmer(params)}
    if why == "max_tokens" and params["max_tokens"] < MOST_TOKENS:
        return "more room", {custom_id: params | {"max_tokens": MOST_TOKENS}}
    if why in MAYBE_TOO_LONG and whole and len(parts := split(claim.text)) > 1:
        return f"{len(parts)} parts", {f"{custom_id}{PART}{n}": for_text(part) for n, part in enumerate(parts, 1)}
    return "a person", {}
