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
    # Step 2: Run the papers a person has already labelled.
    #   Why: without labels there is no accuracy to compare with.
    rows = []
    for paper in papers:
        found = extract(client, ask(paper["text"]), tool=SCORED_TOOL)
        for field in SCORED:
            value, score = (found[field], found["confidence"][field]) if found else (None, 0.0)
            right = found is not None and same(field, value, paper["gold"][field])
            rows.append({"paper": paper["id"], "kind": paper["kind"], "field": field, "value": value,
                         "confidence": score, "right": right})
    return rows


def accuracy(rows: list[dict]) -> float:
    """Share of rows that are right. An empty list has nothing wrong in it, so it counts as 100%."""
    return sum(r["right"] for r in rows) / len(rows) if rows else 1.0


def segment(rows: list[dict], kind: str, field: str) -> list[dict]:
    return [r for r in rows if r["kind"] == kind and r["field"] == field]


def by_segment(rows: list[dict]) -> dict[tuple[str, str], float]:
    # Step 3: Split the accuracy by document type and field.
    #   Why: one overall number can hide a segment that is often wrong.
    #   - A high average only says that the weak segments are small.
    return {(kind, field): accuracy(segment(rows, kind, field)) for kind in KINDS for field in SCORED}


def table(cells: dict[tuple[str, str], str]) -> str:
    """Document types down, fields across."""
    lines = [" " * 14 + "".join(f"{f:>{len(f) + 1}}" for f in SCORED)]
    lines += [f"  {kind:12}" + "".join(f"{cells[kind, f]:>{len(f) + 1}}" for f in SCORED) for kind in KINDS]
    return "\n".join(lines)
