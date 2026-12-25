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

# Names for the types below, from the inside out.
# One finding of a review: its file, line, category, detected_pattern ...
Finding = dict

# The findings of one pull request, in a list.
Findings = list[Finding]

# Each pull request -> its findings: {"PR-61": [finding, finding]}
Reviews = dict[str, Findings]

# Two numbers for one pattern: (findings posted, findings dismissed)
Count = tuple[int, int]

# Each detected_pattern -> its two numbers: {"naming": (3, 3)}
Counts = dict[str, Count]


#   Good practice: ask the model to tag each finding with a pattern from a fixed enum, plus "other", so findings can be counted by what set them off.

#   Bad practice: leaving the cause in free text only: the same mistake gets worded many ways, so you can't see which kind of comment your team keeps dismissing.

# with_detected_pattern(): adds detected_pattern to every finding's shape.
#   def with_detected_pattern(...)  makes a function with this name
#   schema: dict                    input: the shape of a review's answer,
#                                   from findings_schema()
#   -> dict                         returns a copy of it, in which each
#                                   finding also has a detected_pattern
def with_detected_pattern(schema: dict) -> dict:
    # Step 8:

    # deepcopy() copies the schema, inner dicts too, so the one we were given stays as it was.
    schema = deepcopy(schema)

    # We find the shape of one finding inside the schema.
    #   schema["properties"]  the fields of the answer; there is one
    #   ["findings"]          that field: a list of findings
    #   ["items"]             the shape that each finding in the list has
    finding = schema["properties"]["findings"]["items"]

    # We split the fields of a finding in two: all but the last, and the last. The new field is short, so it goes between them.
    #   finding["properties"]  the fields: file, line, category, ..., level
    #   .items()               pairs: a field's name and its own schema
    #   *first                 a list of every pair but the last
    #   last                   the last pair: ("level", {...})
    *first, last = finding["properties"].items()

    # We build the fields again in that order, with the new one before the last.
    #   *first                         lays its pairs out, one by one
    #   ("detected_pattern", PATTERN)  the new pair: the name, and the enum
    #                                  of the patterns that can be named
    #   last                           level stays the last field
    #   dict([...])                    turns the list of pairs into a dict
    finding["properties"] = dict([*first, ("detected_pattern", PATTERN), last])

    # Every field is required, the new one too.
    #   list(finding["properties"])  the names of the fields, as a list
    finding["required"] = list(finding["properties"])

    # We return the new schema.
    return schema


def review_queue(client, prompt: str, categories: list[str]) -> Reviews:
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

# dismissed_by_pattern(): counts what the team dismissed, by pattern.
#   def dismissed_by_pattern(...)  makes a function with this name
#   reviews: Reviews               input: each pull request -> its findings
#   -> Counts                      returns each detected_pattern -> its
#                                  two numbers, the most dismissed first
def dismissed_by_pattern(reviews: Reviews) -> Counts:
    # Step 9:

    # We start with no counts: each pattern will get a pair (posted, dismissed).
    counts: Counts = {}

    # We go through the pull requests, each with its findings.
    #   reviews.items()          pairs: a pull request and its findings
    #   for pr, findings in ...  takes each pair apart into two names
    for pr, findings in reviews.items():
        # We go through the findings of this pull request one by one.
        for finding in findings:
            # We count a finding only when the team has decided about it.
            #   decision_for(pr, finding)  the team's decision on the lines
            #                              of this finding, or None
            #   if decision := ...         keeps it in decision; a finding
            #                              without one is not counted
            if decision := decision_for(pr, finding):
                # We read the pattern's two numbers so far.
                #   finding["detected_pattern"]  the pattern: "naming"
                #   counts.get(..., (0, 0))      its pair so far, or
                #                                (0, 0) the first time
                #   posted, dismissed = ...      fills two names at once
                posted, dismissed = counts.get(finding["detected_pattern"], (0, 0))

                # We store the pair again, with this finding counted.
                #   posted + 1               one more finding
                #   decision["problem"]      what the problem is, or
                #                            None when the team said
                #                            there is none
                #   not decision["problem"]  True when it was dismissed
                #   dismissed + (not ...)    True adds 1, False adds 0
                counts[finding["detected_pattern"]] = (posted + 1, dismissed + (not decision["problem"]))

    # We return the counts in order: the most dismissed first, then the most posted.
    #   counts.items()        pairs: a pattern and its two numbers
    #   sorted(..., key=...)  sorts the pairs by what key gives for each
    #   lambda item: (...)    a small function without a name: gets one
    #                         pair, gives the two numbers to sort by
    #   -item[1][1]           minus the number dismissed, so high is first
    #   -item[1][0]           minus the number posted, for equal ones
    #   dict(...)             turns the sorted pairs back into a dict
    return dict(sorted(counts.items(), key=lambda item: (-item[1][1], -item[1][0])))


def fix_first(counts: Counts) -> str:
    """The pattern with the most dismissed findings and no problem among them, or "" when there is none."""
    return next((pattern for pattern, (posted, dismissed) in counts.items() if dismissed == posted), "")
