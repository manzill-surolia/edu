"""
S6.5 · Why a request in a batch failed, and the change that fixes it

  cause                                    the next batch gets
  too long                                 one request per page
  max_tokens (the reply was cut off)       the same request with twice the room
  no tool call (a text reply)              the same request plus the firmer instruction of S6.1
  expired, a server error, or              the same request
    schema_enforcement_failed
  anything else, such as refusal           nothing: a person takes the document
"""

from __future__ import annotations

from batch.split import split
from documents.reader import PAGE_BREAK
from extraction.extract import FIRMER, read_call, request_params
from extraction.few_shot import with_examples

# Nothing in these requests was wrong, so the same request can succeed next time.
SAME_AGAIN = ("expired", "api_error", "overloaded_error", "timeout_error", "rate_limit_error",
              "schema_enforcement_failed")


def failure(result) -> str:
    """Why a request gave no usable record, or "" if it did."""
    if result.type == "succeeded":  # the request ran; its reply can still be cut off or refused
        return read_call(result.message)[1]
    if result.type == "errored":
        error = result.error.error
        # "prompt is too long": the document is longer than Claude's context window. (A whole batch over
        # 256 MB is refused by create() with a 413, and one over 100,000 requests is refused too: split the
        # batch then, not a document.)
        too_long = error.type == "invalid_request_error" and "too long" in error.message
        return "too long" if too_long else error.type
    return result.type  # expired, or canceled


def fixed_requests(custom_id: str, why: str, params: dict, document: str) -> dict[str, dict]:
    """The requests to send instead: {custom_id: params}. Empty when a person should take it."""
    # Step 4: The cause decides the change. A text reply gets the firmer instruction, as in S6.1. An identical
    # request makes sense only when nothing in it was wrong: the server failed, the 24 hours ran out, or
    # schema_enforcement_failed (the request was valid, so it can succeed next time).
    if why == "too long" and PAGE_BREAK in document:
        return {page_id: request_params(with_examples(page), params["tools"])
                for page_id, page in split(custom_id, document).items()}
    if why == "max_tokens":
        return {custom_id: params | {"max_tokens": params["max_tokens"] * 2}}
    if why == "no tool call":
        firmer = f"{params['messages'][0]['content']}\n{FIRMER}"
        return {custom_id: params | {"messages": [{"role": "user", "content": firmer}]}}
    if why in SAME_AGAIN:
        return {custom_id: params}
    return {}
