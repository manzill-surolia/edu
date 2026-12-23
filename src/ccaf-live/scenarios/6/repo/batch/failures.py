"""
S6.5 · Why a request in a batch failed, and the change that fixes it

  cause                                    the next batch gets
  too long                                 one request per page
  max_tokens (the reply was cut off)       the same request with twice the room
  expired, or an error on the server       the same request
  anything else, such as refusal           nothing: a person takes the document
"""

from __future__ import annotations

from batch.split import split
from documents.reader import PAGE_BREAK
from extraction.extract import read_call, request_params
from extraction.few_shot import with_examples

SAME_AGAIN = ("expired", "api_error", "overloaded_error", "timeout_error", "rate_limit_error",
              "schema_enforcement_failed", "no tool call")


def failure(result) -> str:
    """Why a request gave no usable record, or "" if it did."""
    if result.type == "succeeded":  # the request ran; its reply can still be cut off or refused
        return read_call(result.message)[1]
    if result.type == "errored":
        error = result.error.error
        too_long = error.type == "request_too_large" or "too long" in error.message
        return "too long" if too_long else error.type
    return result.type  # expired, or canceled


def fixed_requests(custom_id: str, why: str, params: dict, document: str) -> dict[str, dict]:
    """The requests to send instead: {custom_id: params}. Empty when a person should take it."""
    # Step 4: The cause decides the change. Sending an identical request only makes sense when the
    # cause was on the server or the 24 hours ran out.
    if why == "too long" and PAGE_BREAK in document:
        return {page_id: request_params(with_examples(page), params["tools"])
                for page_id, page in split(custom_id, document).items()}
    if why == "max_tokens":
        return {custom_id: params | {"max_tokens": params["max_tokens"] * 2}}
    if why in SAME_AGAIN:
        return {custom_id: params}
    return {}
