"""
Decides what to do with each failed paper.

  - Same request again, more room, a split, or a person.
  - A paper that is too long is split, and its parts merged again.
"""

from __future__ import annotations

from extraction.extract import read_record

MAX_CHARS = 12_000  # a rejected paper longer than this is split. Set low for the demo: real Claude takes these whole


#   Good practice: choose each retry from why the request failed: resend server errors and expired requests, raise max_tokens when cut off, split what is too long.

#   Bad practice: resending every failure unchanged: a document that is too long fails the same way every round, until the retries run out.

# next_step(): reads one batch result and says what to do with its paper.
#   def next_step(...)  makes a function with this name; process() in
#                       batch/pipeline.py runs it for every request
#   result              input: one batch result, its type "succeeded",
#                       "errored", "canceled" or "expired"
#   document: str       input: the paper's text, "Title: ...\n..."
#   -> str              returns what comes next: "done", "split",
#                       "more room", "same again" or "review"
def next_step(result, document: str) -> str:
    # Step 3:

    # If the request went through (result.type is "succeeded"), we look at what the model sent back.
    if result.type == "succeeded":
        # If read_record(result.message) finds a finished tool call, the record is there and the paper is done.
        if read_record(result.message) is not None:
            return "done"

        # If the paper filled the context window (stop_reason "model_context_window_exceeded"), there was no room to answer.
        if result.message.stop_reason == "model_context_window_exceeded":
            # If the paper is longer than MAX_CHARS, we return "split": smaller parts fit where the whole did not.
            if len(document) > MAX_CHARS:
                return "split"

            # A paper of MAX_CHARS or less is not split, so we return "review": a person gets it.
            return "review"

        # The dict's get() looks up the stop_reason: cut off at "max_tokens" needs "more room", a "refusal" goes to a person, and anything else, such as text without a tool call, goes "same again".
        #   {"max_tokens": ..., ...}  the stop_reasons that have a step
        #   .get(stop_reason, ...)    the step for this stop_reason
        #   "same again"              the step when it isn't in the dict
        return {"max_tokens": "more room", "refusal": "review"}.get(result.message.stop_reason, "same again")

    # An invalid request (result.error.error.type is "invalid_request_error") fails every time unless it changes.
    if result.type == "errored" and result.error.error.type == "invalid_request_error":
        # If the paper is longer than MAX_CHARS, we return "split": the parts are new requests that can pass.
        if len(document) > MAX_CHARS:
            return "split"

        # Sent unchanged it would fail again, and a paper of MAX_CHARS or less is not split, so we return "review": a person gets it.
        return "review"

    # If the request was canceled, we return "review": a person decides about it.
    if result.type == "canceled":
        return "review"

    # An expired request or a server error is sent again unchanged: we return "same again".
    return "same again"


def split(document: str) -> list[str]:
    """Cut at line ends into parts under MAX_CHARS. Each starts with the title line, so Claude knows the paper."""
    title, *lines = document.splitlines()
    parts, part = [], title
    for line in lines:
        if len(part) + len(line) >= MAX_CHARS:
            parts.append(part)
            part = title
        part += "\n" + line
    return parts + [part]


def paper_of(custom_id: str) -> str:
    """paper-007_part2 belongs to paper-007."""
    return custom_id.split("_part")[0]


def merge(parts: list[dict]) -> dict:
    """One record from the parts of a paper: the first part that states a value wins, and citations are added up."""
    whole = dict(parts[0])
    for part in parts[1:]:
        fills = {f: v for f, v in part.items() if whole[f] is None and v is not None}
        if part["study_type"] != whole["study_type"]:
            fills.pop("study_type_detail", None)  # it describes the other part's type
        whole |= fills
        new = [w for w in part["cited_works"] if w not in whole["cited_works"]]
        whole["cited_works"] = whole["cited_works"] + new
    return whole
