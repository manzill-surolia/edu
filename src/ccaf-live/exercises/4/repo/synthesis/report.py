"""
Builds the report: one section per status, conflicting figures together.
"""

from __future__ import annotations

from coordinator.loop import wrap
from findings.attribution import cite, percentages

# The three statuses a statement can have,
# and the heading of each one's section.
SECTIONS = {
    "established": "WELL ESTABLISHED (two or more sources agree)",
    "contested": "CONTESTED (sources disagree)",
    "single_source": "ONE SOURCE ONLY",
}


def render(statements: list[dict], findings: dict) -> str:
    # Step 4: Structure reports with explicit sections distinguishing well-established findings from contested ones.
    #
    #   A reader should see how firm a statement is before reading it. In the report, resignations sit under WELL ESTABLISHED, the 9% and the 6% under CONTESTED, side by side with their sources and dates, and the feedback for new starters under ONE SOURCE ONLY.
    #
    #   Good practice: lay reports out in sections by how firm each claim is, so readers see at once what is settled and what sources dispute, with every figure cited.
    #   Bad practice: one flat list of statements: a disputed figure reads as sure as a settled one, and readers act on it.
    #
    #   So the report has one section per status, in the order of SECTIONS, and lists every figure of a statement with its citation; render(statements, findings) writes it.
    # lines collects the report's text, line by line.
    lines = []
    # SECTIONS gives the order and the heading of each section. A section with no statements gets no heading.
    for status, heading in SECTIONS.items():
        group = [s for s in statements if s["status"] == status]
        lines += [f"  {heading}"] if group else []
        # Each statement in short lines, then each of its findings: its percentages, and cite(finding) with source and date.
        for s in group:
            lines.append(wrap(s["text"], 4))
            for i in s["finding_ids"]:
                f = findings.get(i)
                figures = ", ".join(sorted(percentages(f["content"]["evidence"]))) if f else "?"
                lines.append(f"      {figures or 'no percentage'}: {cite(f) if f else i}")
            # A contested statement ends with what may explain the difference.
            if s["difference"]:
                lines.append(wrap(f"Why they may differ: {s['difference']}", 6))
    return "\n".join(lines)
