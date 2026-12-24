"""
Measures accuracy on labelled papers, by document type and field.

  - Each row is one value: its confidence and whether it was right.
"""

from __future__ import annotations

from extraction.extract import ask, extract
from extraction.scoring import same
from papers.corpus import KINDS
from schemas.with_confidence import SCORED, SCORED_TOOL


#   Good practice: compare the model's confidence scores with answers a person labelled before you act on them; a score is the model's own estimate, not a measured hit rate.

#   Bad practice: reading a confidence of 0.98 as "right 98 times in 100" without labels: the model can be wrong with high confidence, and nothing shows it.

# We define read_values(): it extracts every paper and returns one row per scored field: the value, its confidence, and whether it matches the person's label (-> list[dict]).
def read_values(client, papers: list[dict]) -> list[dict]:
    # Step 2:

    # rows starts empty; each value we read adds one row.
    rows = []

    # We go through the labelled papers one by one.
    for paper in papers:
        # extract(client, content, tool=SCORED_TOOL) asks for the record with a confidence for each field.
        found = extract(client, ask(paper["text"]), tool=SCORED_TOOL)

        # We go through the fields that carry a score (SCORED).
        for field in SCORED:
            # We take the field's value and its confidence; with no record at all (`a if … else b`), the value is None with confidence 0.0.
            value, score = (found[field], found["confidence"][field]) if found else (None, 0.0)

            # same(field, value, label) from extraction/scoring.py marks the value right or wrong against the person's label; with no record it is wrong.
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

# We define by_segment(): it returns the accuracy of each segment, one document type and one field, as a dict keyed by (kind, field).
def by_segment(rows: list[dict]) -> dict[tuple[str, str], float]:
    # Step 3:

    # For every type in KINDS and field in SCORED, segment(rows, kind, field) picks that segment's rows and accuracy(rows) gives the share right (the braces build a dict in a short for loop).
    return {(kind, field): accuracy(segment(rows, kind, field)) for kind in KINDS for field in SCORED}


def table(cells: dict[tuple[str, str], str]) -> str:
    """Document types down, fields across."""
    lines = [" " * 14 + "".join(f"{f:>{len(f) + 1}}" for f in SCORED)]
    lines += [f"  {kind:12}" + "".join(f"{cells[kind, f]:>{len(f) + 1}}" for f in SCORED) for kind in KINDS]
    return "\n".join(lines)
