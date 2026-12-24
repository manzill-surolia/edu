"""
Decides what to do with each failed paper.

  - Same request again, more room, a split, or a person.
  - A paper that is too long is split, and its parts merged again.
"""

from __future__ import annotations

from extraction.extract import read_record

MAX_CHARS = 12_000  # a rejected paper longer than this is split. Set low for the demo: real Claude takes these whole


def next_step(result, document: str) -> str:
    """"done", "split", "more room", "same again", or "review" for a person."""
    # Step 3: Handle failures by custom_id: pick the next move for each paper from the kind of outcome.
    #
    #   Requests fail for very different reasons. A server error or an expired request is not the paper's fault, and the same request may work next time. paper-033 ran out of room (max_tokens) before its record was done, so it needs more; paper-007 is too long, and sent whole again it would fail every time. A refusal is a case for a person.
    #
    #   Good practice: choose each retry from why the request failed: resend server errors and expired requests, raise max_tokens when cut off, split what is too long.
    #   Bad practice: resending every failure unchanged: a document that is too long fails the same way every round, until the retries run out.
    #
    #   So each paper's result is sorted into "done", "same again", "more room", "split" or "review": next_step(result, document) decides, and process() asks it for every custom_id.
    # A result that succeeded is done only when read_record(message) finds a record in it.
    if result.type == "succeeded":
        if read_record(result.message) is not None:
            return "done"
        # The paper fitted, but left no room to answer: a long one is split, a short one goes to a person.
        if result.message.stop_reason == "model_context_window_exceeded":
            return "split" if len(document) > MAX_CHARS else "review"
        # Cut off at max_tokens, it needs more room, and a refusal goes to a person; anything else, such as text without a tool call, goes again.
        return {"max_tokens": "more room", "refusal": "review"}.get(result.message.stop_reason, "same again")
    # An invalid request fails every time unless it changes: a paper longer than MAX_CHARS is split, any other goes to a person.
    if result.type == "errored" and result.error.error.type == "invalid_request_error":
        return "split" if len(document) > MAX_CHARS else "review"
    # A canceled request goes to a person; an expired one or a server error is sent again unchanged.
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
