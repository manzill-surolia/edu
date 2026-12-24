"""
Why a request in a batch failed, and the change that fixes it.

  cause                           the next batch gets
  too long                        one request per page
  max_tokens (reply cut off)      the same request, twice the room
  no tool call (a text reply)     the same, plus the firmer instruction
  expired, a server error, or     the same request
    schema_enforcement_failed
  anything else, such as refusal  nothing: a person takes the document
"""

from __future__ import annotations

from batch.split import split
from documents.reader import PAGE_BREAK
from extraction.extract import FIRMER, read_call, request_params
from extraction.few_shot import with_examples

# Nothing in these requests was wrong, so the same one can succeed next time.
SAME_AGAIN = ("expired", "api_error", "overloaded_error", "timeout_error", "rate_limit_error",
              "schema_enforcement_failed")


def failure(result) -> str:
    """Why a request gave no usable record, or "" if it did."""
    if result.type == "succeeded":  # the request ran; its reply can still be cut off or refused
        return read_call(result.message)[1]
    if result.type == "errored":
        error = result.error.error
        # "prompt is too long": the document is longer than the context window.
        # A whole batch over 256 MB, or over 100,000 requests, is refused by
        # create() instead: split the batch then, not a document.
        too_long = error.type == "invalid_request_error" and "too long" in error.message
        return "too long" if too_long else error.type
    return result.type  # expired, or canceled


def fixed_requests(custom_id: str, why: str, params: dict, document: str) -> dict[str, dict]:
    """The requests to send instead: {custom_id: params}. Empty when a person should take it."""
    # Step 4: Handle batch failures with appropriate modifications, such as chunking documents that exceeded context limits.
    #
    #   The same request would most likely fail the same way, so the cause decides the change. In this scripted run MS-900 is a scan of hundreds of pages, longer than Claude's context window, TW-1128's reply was cut off by max_tokens, and GS-77 ran out of its 24 hours.
    #
    #   Good practice: fix each failed batch request by its cause: split a too-long input, give a cut-off reply more max_tokens, resend an expired one, pass a refusal to a person.
    #   Bad practice: resending every failed request unchanged: an input too long for the context window, or a reply cut off by max_tokens, fails the same way again.
    #
    #   So a document too long goes page by page, a cut-off reply gets twice the room, a text reply the firmer line, and a request with nothing wrong in it goes again as it was: fixed_requests(custom_id, why, params, document) returns them.
    # A document too long for one request is chunked, if it has page breaks: split(doc_id, document) gives one request per page, each with its own custom_id, such as MS-900-p1.
    if why == "too long" and PAGE_BREAK in document:
        return {page_id: request_params(with_examples(page), params["tools"])
                for page_id, page in split(custom_id, document).items()}
    # A reply cut off by max_tokens gets the same request with twice the max_tokens.
    if why == "max_tokens":
        return {custom_id: params | {"max_tokens": params["max_tokens"] * 2}}
    # A text reply gets the same document with FIRMER at the end, which asks for one tool call and no text.
    if why == "no tool call":
        firmer = f"{params['messages'][0]['content']}\n{FIRMER}"
        return {custom_id: params | {"messages": [{"role": "user", "content": firmer}]}}
    # Nothing in the request was wrong (a server error, the 24 hours ran out, schema_enforcement_failed): a cause in SAME_AGAIN sends it unchanged.
    if why in SAME_AGAIN:
        return {custom_id: params}
    # Anything else, such as a refusal, gets no new request: an empty dict means a person takes the document.
    return {}
