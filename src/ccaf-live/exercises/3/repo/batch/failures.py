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
    # Step 3: Pick the next move from the kind of outcome.
    #   Why: some failures are not the paper's fault; others need a change.
    #   - Expired, server error, or text without a record: send it again.
    #   - An invalid request fails every time unless it changes.
    #   - A refusal or a canceled request goes to a person.
    if result.type == "succeeded":
        if read_record(result.message) is not None:
            return "done"
        if result.message.stop_reason == "model_context_window_exceeded":  # it fitted, but left no room to answer
            return "split" if len(document) > MAX_CHARS else "review"
        return {"max_tokens": "more room", "refusal": "review"}.get(result.message.stop_reason, "same again")
    if result.type == "errored" and result.error.error.type == "invalid_request_error":
        return "split" if len(document) > MAX_CHARS else "review"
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
