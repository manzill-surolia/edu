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


#   Good practice: lay reports out in sections by how firm each claim is, so readers see at once what is settled and what sources dispute, with every figure cited.

#   Bad practice: one flat list of statements: a disputed figure reads as sure as a settled one, and readers act on it.

# We define render(): it lays the report out in one section per status, each statement with its findings' figures and sources, and returns it as one text (-> str).
def render(statements: list[dict], findings: dict) -> str:
    # Step 4:

    # lines starts empty and gets the report one line at a time.
    lines = []

    # SECTIONS gives the order and the heading of each section, as (status, heading) pairs from items().
    for status, heading in SECTIONS.items():
        # group holds the statements with this status (the brackets are a short for loop).
        group = [s for s in statements if s["status"] == status]

        # A section with no statements gets no heading: the `if … else` adds the heading only when group is not empty.
        lines += [f"  {heading}"] if group else []

        # We go through the statements of this section.
        for s in group:
            # Each statement goes in short lines, by wrap(text, 4).
            lines.append(wrap(s["text"], 4))

            # Then each of its findings, one line each.
            for i in s["finding_ids"]:
                # findings.get(i) gives the finding, or None for an id that does not exist.
                f = findings.get(i)

                # figures is the finding's percentages, sorted and joined by ", "; "?" when the finding does not exist.
                figures = ", ".join(sorted(percentages(f["content"]["evidence"]))) if f else "?"

                # The line gives the figures, or 'no percentage', and cite(finding) with source and date, or just the id when there is no such finding.
                lines.append(f"      {figures or 'no percentage'}: {cite(f) if f else i}")

            # If the statement has a difference (a contested one), it ends with what may explain it, in short lines by wrap().
            if s["difference"]:
                lines.append(wrap(f"Why they may differ: {s['difference']}", 6))

    # "\n".join() puts the lines one under another, as one text.
    return "\n".join(lines)
