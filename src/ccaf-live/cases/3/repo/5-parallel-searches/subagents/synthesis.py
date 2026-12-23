"""
C3.5 · The synthesis subagent: the report, and its gaps in a field of their own

It has no tools, so it can't search for a gap itself: it names the gap, and the coordinator sends a search for it. The
gaps are a list of names, not a sentence somewhere in the report. Code and coordinator can act on a list.
"""

from __future__ import annotations

import json

from coordinator.coverage import Brief
from subagents.runner import Result, obj, rows, run_subagent

SECONDS = 60  # pretend time for one draft


def report_format(brief: Brief) -> dict:
    text = {"type": "string"}
    return obj(
        statements={"type": "array", "description": "The report, 1-2 sentences each",
                    "items": obj(text=text, source_ids={"type": "array", "items": text, "description": "The findings behind it"})},
        coverage_gaps={"type": "array", "description": "What the report has to cover and no finding does. Empty if there is none",
                       "items": obj(note={**text, "description": "What is missing, in one sentence"},
                                    missing={"type": "string", "enum": list(brief.needs)})})


def synthesize(client, prompt: str, brief: Brief, findings: list[dict]) -> Result:
    """One draft. The program adds all findings to the coordinator's prompt, so none can get lost on the way."""
    areas = "\n".join(f"- {name}: {about}" for name, about in brief.areas.items())
    task = (f"{prompt}\n\nTopic: {brief.topic}\nThe report has to cover these areas:\n{areas}\n"
            f"and it needs sources from each of these regions: {', '.join(brief.regions)}\n\n"
            f"Findings:\n{json.dumps(findings, indent=1)}")
    reply, stopped = run_subagent(client, "synthesis", task, report_format(brief))

    known, statements = {f["source_id"] for f in findings}, []
    for row in rows(reply, "statements"):
        ids = row.get("source_ids") if isinstance(row.get("source_ids"), list) else []
        ids = [i for i in ids if isinstance(i, str) and i in known]
        if ids and isinstance(row.get("text"), str) and row["text"].strip():  # a statement without a source is left out
            statements.append({"text": row["text"].strip(), "source_ids": ids})
    if not stopped and not statements:
        stopped = "no statement in it has a source"
    gaps = [gap for gap in rows(reply, "coverage_gaps") if gap.get("missing") in brief.needs]
    return Result(report=None if stopped else {"statements": statements, "coverage_gaps": gaps}, stopped=stopped, seconds=SECONDS)
