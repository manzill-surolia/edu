"""
Measures accuracy on labelled papers, by document type and field.

  - Each row is one value: its confidence and whether it was right.
"""

from __future__ import annotations

from extraction.extract import ask, extract
from extraction.scoring import same
from papers.corpus import KINDS
from schemas.with_confidence import SCORED, SCORED_TOOL


def read_values(client, papers: list[dict]) -> list[dict]:
    """One row per field: the value, its confidence, and whether it matches the label."""
    # Step 2: Run the labeled validation sets: papers a person has already labelled, one row per field.
    #
    #   A confidence score is only Claude's own opinion of itself: 0.98 does not mean "right 98 times in 100" until it is compared with the truth. For set A, the labelled papers, a person has already written the right record, so each value Claude gives, with its score, can be marked right or wrong.
    #
    #   Good practice: compare Claude's confidence scores with answers a person labelled before you act on them; a score is Claude's own estimate, not a measured hit rate.
    #   Bad practice: reading a confidence of 0.98 as "right 98 times in 100" without labels: Claude can be wrong with high confidence, and nothing shows it.
    #
    #   So every labelled paper is extracted with the confidence tool, and each scored field becomes one row: read_values(client, papers) builds the rows.
    rows = []
    for paper in papers:
        # extract(client, content, tool=SCORED_TOOL) asks for the record with a confidence for each field.
        found = extract(client, ask(paper["text"]), tool=SCORED_TOOL)
        for field in SCORED:
            # With no record at all, the field counts as wrong, with confidence 0.0.
            value, score = (found[field], found["confidence"][field]) if found else (None, 0.0)
            # same(field, value, label) from extraction/scoring.py marks the value right or wrong against the person's label.
            right = found is not None and same(field, value, paper["gold"][field])
            # One row per value: the paper, its document type, the field, the value, its confidence and whether it was right.
            rows.append({"paper": paper["id"], "kind": paper["kind"], "field": field, "value": value,
                         "confidence": score, "right": right})
    return rows


def accuracy(rows: list[dict]) -> float:
    """Share of rows that are right. An empty list has nothing wrong in it, so it counts as 100%."""
    return sum(r["right"] for r in rows) / len(rows) if rows else 1.0


def segment(rows: list[dict], kind: str, field: str) -> list[dict]:
    return [r for r in rows if r["kind"] == kind and r["field"] == field]


def by_segment(rows: list[dict]) -> dict[tuple[str, str], float]:
    # Step 3: Analyze accuracy by document type and field to verify consistent performance.
    #
    #   Aggregate accuracy metrics can hide a weak spot. In the scripted run set A is 95% right overall, yet sample_size in narrative papers is right only 40% of the time: those papers tell their numbers in a sentence, and Claude often counts in the people who left. A high average only means that the weak segments are small.
    #
    #   Good practice: break accuracy down by document type and field before you trust Claude's output; a high average can hide one field it often gets wrong.
    #   Bad practice: reporting one overall number: 95% right overall can hide a field, such as a sample size told in a sentence, that is right only 40% of the time.
    #
    #   So the same rows are split into one segment per document type and field, each with its own accuracy: by_segment(rows) returns them.
    # segment(rows, kind, field) keeps one type's rows for one field, and accuracy(rows) gives the share of them that is right.
    return {(kind, field): accuracy(segment(rows, kind, field)) for kind in KINDS for field in SCORED}


def table(cells: dict[tuple[str, str], str]) -> str:
    """Document types down, fields across."""
    lines = [" " * 14 + "".join(f"{f:>{len(f) + 1}}" for f in SCORED)]
    lines += [f"  {kind:12}" + "".join(f"{cells[kind, f]:>{len(f) + 1}}" for f in SCORED) for kind in KINDS]
    return "\n".join(lines)
