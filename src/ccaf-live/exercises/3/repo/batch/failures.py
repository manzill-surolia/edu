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

# We define next_step(): it reads one batch result and its paper (document) and returns, as text (-> str), what to do next: "done", "split", "more room", "same again" or "review" for a person.
def next_step(result, document: str) -> str:
    # Step 3:

    # If the request went through (result.type is "succeeded"), we look at what the model sent back.
    if result.type == "succeeded":
        # If read_record(result.message) finds a finished tool call, the record is there and the paper is done.
        if read_record(result.message) is not None:
            return "done"

        # If the paper filled the context window (stop_reason "model_context_window_exceeded"), there was no room to answer: a paper longer than MAX_CHARS is split, a short one goes to a person.
        if result.message.stop_reason == "model_context_window_exceeded":
            return "split" if len(document) > MAX_CHARS else "review"

        # The dict's get() looks up the stop_reason: cut off at "max_tokens" needs "more room", a "refusal" goes to a person, and anything else, such as text without a tool call, goes "same again".
        return {"max_tokens": "more room", "refusal": "review"}.get(result.message.stop_reason, "same again")

    # An invalid request (result.error.error.type is "invalid_request_error") fails every time unless it changes: a paper longer than MAX_CHARS is split, any other goes to a person.
    if result.type == "errored" and result.error.error.type == "invalid_request_error":
        return "split" if len(document) > MAX_CHARS else "review"

    # A canceled request goes to a person; an expired one or a server error is sent again unchanged (`a if … else b` picks one).
    return "review" if result.type == "canceled" else "same again"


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
