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
    # Step 4: Write one section per status.
    #   Why: a reader sees how firm a statement is before reading it.
    #   - Contested figures stand side by side, each with source and date.
    lines = []
    for status, heading in SECTIONS.items():
        group = [s for s in statements if s["status"] == status]
        lines += [f"  {heading}"] if group else []
        for s in group:
            lines.append(wrap(s["text"], 4))
            for i in s["finding_ids"]:
                f = findings.get(i)
                figures = ", ".join(sorted(percentages(f["content"]["evidence"]))) if f else "?"
                lines.append(f"      {figures or 'no percentage'}: {cite(f) if f else i}")
            if s["difference"]:
                lines.append(wrap(f"Why they may differ: {s['difference']}", 6))
    return "\n".join(lines)
