"""
Measures accuracy on labelled papers, by document type and field.

  - Each row is one value: its confidence and whether it was right.
"""

from __future__ import annotations

from extraction.extract import ask, extract
from extraction.scoring import same
from papers.corpus import KINDS
from schemas.with_confidence import SCORED, SCORED_TOOL

# Segment: one document type and one field, ("narrative", "sample_size").
Segment = tuple[str, str]

# ShareBySegment: each segment -> the share of its values that is right.
ShareBySegment = dict[Segment, float]


#   Good practice: compare the model's confidence scores with answers a person labelled before you act on them; a score is the model's own estimate, not a measured hit rate.

#   Bad practice: reading a confidence of 0.98 as "right 98 times in 100" without labels: the model can be wrong with high confidence, and nothing shows it.

# read_values(): extracts every paper and gives one row per scored field: the value, its confidence, and whether it matches the person's label.
#   def read_values(...)  makes a function with this name; main() in
#                         review/routing.py calls it for set A and set B
#   client                input: the connection to the model
#   papers: list[dict]    input: the papers, each with its text and its
#                         labels ("gold"), such as a narrative paper
#   -> list[dict]         returns one row per value: {"paper": ...,
#                         "field": "sample_size", "confidence": 0.9, ...}
def read_values(client, papers: list[dict]) -> list[dict]:
    # Step 2:

    # rows starts empty; each value we read adds one row.
    rows = []

    # We go through the labelled papers one by one.
    for paper in papers:
        # extract() sends the paper's text to the model with SCORED_TOOL and gets the record with a confidence for each field, or None.
        #   ask(paper["text"])  the request: the paper's text and what to do
        #   tool=SCORED_TOOL    the tool whose input is the scored record
        found = extract(client, ask(paper["text"]), tool=SCORED_TOOL)

        # We go through the fields that carry a score (SCORED).
        for field in SCORED:
            # If a record came back, we read the field and its score from it.
            if found:
                # We take the field's value from the record.
                value = found[field]

                # We take the record's confidence scores, one per field in SCORED.
                confidences = found["confidence"]

                # We take this field's score from them.
                score = confidences[field]
            else:
                # With no record at all, we set the value to None.
                value = None

                # We set its confidence, score, to 0.0.
                score = 0.0

            # same(field, value, label) from extraction/scoring.py marks the value right or wrong against the person's label; with no record it is wrong.
            #   found is not None     a record came back
            #   and same(...)         only then is the value compared
            #   paper["gold"][field]  the person's label for the field
            right = found is not None and same(field, value, paper["gold"][field])

            # We append one row: the paper, its document type, the field, the value, its confidence and whether it was right.
            rows.append({"paper": paper["id"], "kind": paper["kind"], "field": field, "value": value,
                         "confidence": score, "right": right})

    # We return all the rows.
    return rows


def accuracy(rows: list[dict]) -> float:
    """Share of rows that are right. An empty list has nothing wrong in it, so it counts as 100%."""
    return sum(r["right"] for r in rows) / len(rows) if rows else 1.0


def segment(rows: list[dict], kind: str, field: str) -> list[dict]:
    return [r for r in rows if r["kind"] == kind and r["field"] == field]


#   Good practice: break accuracy down by document type and field before you trust the model's output; a high average can hide one field it often gets wrong.

#   Bad practice: reporting one overall number: 95% right overall can hide a field, such as a sample size told in a sentence, that is right only 40% of the time.

# by_segment(): the accuracy of each segment, one document type and one field.
#   def by_segment(...)  makes a function with this name; measure() and
#                        main() in review/routing.py call it
#   rows: list[dict]     input: value rows from read_values()
#   -> ShareBySegment    returns each (kind, field) -> its share right,
#                        such as ("narrative", "sample_size") -> 0.4
def by_segment(rows: list[dict]) -> ShareBySegment:
    # Step 3:

    # We start an empty dict: each segment, (kind, field), will lead to the share of its values that is right.
    shares = {}

    # We go through the document types in KINDS.
    for kind in KINDS:
        # For each type, we go through the fields in SCORED.
        for field in SCORED:
            # segment() picks the rows of this type and field.
            segment_rows = segment(rows, kind, field)

            # accuracy() gives the share of them that is right, and we file it under (kind, field).
            shares[(kind, field)] = accuracy(segment_rows)

    # We return the share right of every segment.
    return shares


def table(cells: dict[tuple[str, str], str]) -> str:
    """Document types down, fields across."""
    lines = [" " * 14 + "".join(f"{f:>{len(f) + 1}}" for f in SCORED)]
    lines += [f"  {kind:12}" + "".join(f"{cells[kind, f]:>{len(f) + 1}}" for f in SCORED) for kind in KINDS]
    return "\n".join(lines)
