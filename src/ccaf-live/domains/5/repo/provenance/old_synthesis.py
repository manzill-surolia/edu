"""The report as it was: a claim and a number from each paper, no source.

It runs with scripted replies only. The papers are the same as today.
  - What differs is what goes from one step to the next.
  - The readers hand over no source.
  - The report's data have no date.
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

        #   Good practice: keep each claim tied to its source and date through every summary step, because the model can't name a source it was never given.

        #   Bad practice: pooling bare numbers without their sources, as old_synthesis.py does: the report can invent an average and mistake old figures for a conflict.

        # Step 1:

        everything += answer["findings"] if answer else []
    # The log shows each question's figures as the synthesis gets them: numbers, with no source and no date.
    for question in questions:
        figures = [f"{f['value']:g}%" for f in everything if f["question"] == question]
        log(f"[1] {question}: {', '.join(figures) or 'nothing'}")
    # ask_in_shape(client, OLD_SYNTHESIS, json.dumps(everything), report) can't name a source that it never got.
    report = shape(text=TEXT, figures=list_of(shape(**FIGURE)))
    return ask_in_shape(client, OLD_SYNTHESIS, json.dumps(everything), report) or {"text": "", "figures": []}
