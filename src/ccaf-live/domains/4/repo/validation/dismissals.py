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


#   Good practice: ask the model to tag each finding with a pattern from a fixed enum, plus "other", so findings can be counted by what set them off.

#   Bad practice: leaving the cause in free text only: the same mistake gets worded many ways, so you can't see which kind of comment your team keeps dismissing.

# We define with_detected_pattern(): it returns a copy of the findings schema in which every finding also names its detected_pattern (-> dict).
def with_detected_pattern(schema: dict) -> dict:
    # Step 8:

    # deepcopy() copies the schema, inner dicts too, so the one we were given stays as it was.
    schema = deepcopy(schema)

    # We take the schema of one finding, the items of the findings list.
    finding = schema["properties"]["findings"]["items"]

    # detected_pattern is short, so it goes just before level, the last field: `*first` takes every field but the last, `last` takes level.
    *first, last = finding["properties"].items()

    # We build the fields again in that order, with ("detected_pattern", PATTERN), the enum, between them (`*` lays the list out item by item).
    finding["properties"] = dict([*first, ("detected_pattern", PATTERN), last])

    # Every field is required, the new one too: list() takes the names of the fields.
    finding["required"] = list(finding["properties"])

    # We return the new schema.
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


#   Good practice: count which patterns your team dismisses most and write the next prompt rule for that one; keep the patterns that are never dismissed.

#   Bad practice: tuning the prompt from a few annoying comments: you fix what you happen to see, and may switch off findings that are always right.

# We define dismissed_by_pattern(): it counts, for each detected_pattern, the findings posted and the ones the team dismissed (-> dict of (posted, dismissed)).
def dismissed_by_pattern(reviews: dict[str, list[dict]]) -> dict[str, tuple[int, int]]:
    # Step 9:

    # We start with no counts: each pattern will get a pair (posted, dismissed).
    counts: dict[str, tuple[int, int]] = {}

    # We go through each pull request and its findings (items() gives both).
    for pr, findings in reviews.items():
        # We go through the findings of this pull request one by one.
        for finding in findings:
            # decision_for(pr, finding) is what the team decided (`:=` keeps it in `decision`); a finding nobody has decided on yet is left out of the count.
            if decision := decision_for(pr, finding):
                # We read the pattern's counts so far with get(), (0, 0) the first time.
                posted, dismissed = counts.get(finding["detected_pattern"], (0, 0))

                # We add one posted, and one dismissed when the team said it is no problem (True counts as 1).
                counts[finding["detected_pattern"]] = (posted + 1, dismissed + (not decision["problem"]))

    # We return the counts sorted with the most dismissed first, then the most posted (the minus signs in the key sort from high to low).
    return dict(sorted(counts.items(), key=lambda item: (-item[1][1], -item[1][0])))


def fix_first(counts: dict[str, tuple[int, int]]) -> str:
    """The pattern with the most dismissed findings and no problem among them, or "" when there is none."""
    return next((pattern for pattern, (posted, dismissed) in counts.items() if dismissed == posted), "")
