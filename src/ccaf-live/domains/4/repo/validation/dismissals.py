"""
What the team dismissed in reviews, counted by what set each one off.

Each finding of a review names the code construct behind it.
  - detected_pattern is an enum, so findings can be grouped.
  - backend/decisions.py says which findings the team dismissed.
  - The pattern dismissed most is the next rule the prompt needs.
"""

from __future__ import annotations

from copy import deepcopy

from criteria.request import NotReviewed, findings_schema, read_findings, review_request
from criteria.review_desk import QUEUE
from criteria.score import decision_for

PATTERNS = ["naming", "import_order", "missing_docstring", "missing_type_hints", "unclear_comment", "docstring_mismatch",
            "off_by_one", "silent_skip", "sql_in_text", "open_resource", "float_money", "security_note", "plain_text_secret",
            "other"]
PATTERN = {"type": "string", "enum": PATTERNS, "description": "The construct in the code that made you write this finding"}


def with_detected_pattern(schema: dict) -> dict:
    # Step 8: Add detected_pattern to every finding, in fixed words.
    #   Why: a dismissed finding then says which construct set it off.
    #   - An enum: one construct is one name, however it is phrased.
    #   - "other" keeps a new construct from being filed under a wrong one.
    #   - Short, so it goes before level, the last field.
    schema = deepcopy(schema)
    finding = schema["properties"]["findings"]["items"]
    *first, last = finding["properties"].items()
    finding["properties"] = dict([*first, ("detected_pattern", PATTERN), last])
    finding["required"] = list(finding["properties"])
    return schema


def review_queue(client, prompt: str, categories: list[str]) -> dict[str, list[dict]]:
    """{pull request: its findings, each with its detected_pattern}. A review that broke off is left out of the count."""
    schema, reviews = with_detected_pattern(findings_schema(categories)), {}
    for pr in QUEUE:
        try:
            reviews[pr] = read_findings(client.messages.create(**review_request(pr, prompt, schema)))
        except NotReviewed:
            continue
    return reviews


def dismissed_by_pattern(reviews: dict[str, list[dict]]) -> dict[str, tuple[int, int]]:
    # Step 9: Count the dismissed findings by their detected_pattern.
    #   Why: a pattern the team always dismisses is what to fix in the prompt.
    #   - The team's decisions say what was dismissed, not Claude.
    #   - A finding nobody has decided on yet is left out.
    counts: dict[str, tuple[int, int]] = {}
    for pr, findings in reviews.items():
        for finding in findings:
            if decision := decision_for(pr, finding):
                posted, dismissed = counts.get(finding["detected_pattern"], (0, 0))
                counts[finding["detected_pattern"]] = (posted + 1, dismissed + (not decision["problem"]))
    return dict(sorted(counts.items(), key=lambda item: (-item[1][1], -item[1][0])))


def fix_first(counts: dict[str, tuple[int, int]]) -> str:
    """The pattern with the most dismissed findings and no problem among them, or "" when there is none."""
    return next((pattern for pattern, (posted, dismissed) in counts.items() if dismissed == posted), "")
