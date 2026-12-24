"""
D5.6 · The report as it was: a claim and a number from each paper, and nothing about where they come from

It runs with scripted replies only. The papers are the same as today. What differs is what goes from one step to the next: the
readers hand over no source, and the report's data have no date.
"""

from __future__ import annotations

import json

from agent.answers import TEXT, ask_in_shape, list_of, shape
from backend.papers import Paper
from provenance.read_paper import open_paper

OLD_READ = """You read one paper for a market report of Reedmoor Bank, a small bank. Return a claim and its figure for each question that \
the paper answers."""
OLD_SYNTHESIS = """You write a market report for Reedmoor Bank, a small bank, from the claims in the message. Return a short text, and the \
figures for the planning table."""
FIGURE = {"value": {"type": "number"}, "question": TEXT}


def old_report(client, papers: list[Paper], questions: dict[str, str], log) -> dict:
    """{"text": ..., "figures": [{"value", "question"}]}"""
    everything = []
    for paper in papers:
        text, closed = open_paper(paper)
        if closed:
            continue
        answer = ask_in_shape(client, OLD_READ, f"{json.dumps(questions)}\n\n{text}", shape(findings=list_of(shape(claim=TEXT, **FIGURE))))
        # Step 1: Here it is still known which paper has said this. The next line puts it on one pile with all the others,
        # so the synthesis gets numbers without a source. No prompt can make it name what it never got.
        everything += answer["findings"] if answer else []
    for question in questions:
        figures = [f"{f['value']:g}%" for f in everything if f["question"] == question]
        log(f"[1] {question}: {', '.join(figures) or 'nothing'}")
    report = shape(text=TEXT, figures=list_of(shape(**FIGURE)))
    return ask_in_shape(client, OLD_SYNTHESIS, json.dumps(everything), report) or {"text": "", "figures": []}
