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


#   Good practice: fix each failed batch request by its cause: split a too-long input, give a cut-off reply more max_tokens, resend an expired one, pass a refusal to a person.

#   Bad practice: resending every failed request unchanged: an input too long for the context window, or a reply cut off by max_tokens, fails the same way again.

# We define fixed_requests(): it gives the requests to send instead, as a dict {custom_id: params} (-> dict[str, dict]), and an empty dict when a person should take the document.
def fixed_requests(custom_id: str, why: str, params: dict, document: str) -> dict[str, dict]:
    # Step 4:

    # If it was too long and has page breaks (PAGE_BREAK), split() cuts it into pages, and each page gets its own request_params(), with_examples() and the same tools (the braces are a short for loop).
    if why == "too long" and PAGE_BREAK in document:
        return {page_id: request_params(with_examples(page), params["tools"])
                for page_id, page in split(custom_id, document).items()}

    # A reply cut off by max_tokens gets the same request with twice the max_tokens (`a | b` merges two dicts, and b's value wins).
    if why == "max_tokens":
        return {custom_id: params | {"max_tokens": params["max_tokens"] * 2}}

    # A text reply gets the same document with FIRMER at the end, which asks for one tool call and no text.
    if why == "no tool call":
        # We put FIRMER on a new line after the content of the first message (params['messages'][0]['content']).
        firmer = f"{params['messages'][0]['content']}\n{FIRMER}"

        # We return the same request with its messages swapped for one user message holding that text (`a | b` merges two dicts).
        return {custom_id: params | {"messages": [{"role": "user", "content": firmer}]}}

    # Nothing in the request was wrong (a server error, the 24 hours ran out, schema_enforcement_failed): a cause in SAME_AGAIN sends it unchanged.
    if why in SAME_AGAIN:
        return {custom_id: params}

    # Anything else, such as a refusal, gets no new request: an empty dict means a person takes the document.
    return {}
