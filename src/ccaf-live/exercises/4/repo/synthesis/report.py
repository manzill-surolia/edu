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

# render(): lays the report out in one section per status, each statement with its findings' figures and sources.
#   def render(...)         makes a function with this name;
#                           research_report() in conflicts.py and
#                           coordinator/pipeline.py call it
#   statements: list[dict]  input: the last draft's statements,
#                           [RESIGN, KEPT_BOTH, FEEDBACK]
#   findings: dict          input: the checked findings by id, "F1" to "F5"
#   -> str                  returns the report as one text, from
#                           "  WELL ESTABLISHED (two or more ..." down
def render(statements: list[dict], findings: dict) -> str:
    # Step 4:

    # lines starts empty and gets the report one line at a time.
    lines = []

    # SECTIONS gives the order and the heading of each section, as (status, heading) pairs from items().
    for status, heading in SECTIONS.items():
        # group will hold the statements with this status.
        group = []

        # We go through all the statements.
        for statement in statements:
            # If the statement has this section's status, we add it to group.
            if statement["status"] == status:
                group.append(statement)

        # If group is not empty, we add the section's heading; a section with no statements gets no heading.
        if group:
            lines.append(f"  {heading}")

        # We go through the statements of this section.
        for s in group:
            # Each statement goes in short lines, by wrap(text, 4).
            lines.append(wrap(s["text"], 4))

            # Then each of its findings, one line each.
            for i in s["finding_ids"]:
                # findings.get(i) gives the finding, or None for an id that does not exist.
                f = findings.get(i)

                # If the finding exists, we work out its figures.
                if f:
                    # percentages() finds the percentages in its excerpt, as a set: {"9%"}.
                    found = percentages(f["content"]["evidence"])

                    # sorted() puts them in order, as a list.
                    found_in_order = sorted(found)

                    # figures is them joined by ", ": "9%".
                    figures = ", ".join(found_in_order)
                else:
                    # If there is no such finding, figures is "?".
                    figures = "?"

                # If the finding exists, cite(f) gives its source and date: "https://example.com/reports/remote-output, 2024-11-18".
                if f:
                    source = cite(f)
                else:
                    # If not, we show just the id.
                    source = i

                # We add the line: the figures, or 'no percentage' when there are none (the `or` gives the second text), then the source.
                #   figures or '...'  "9%", or 'no percentage' if empty
                #   {source}          its source and date, or the id
                lines.append(f"      {figures or 'no percentage'}: {source}")

            # If the statement has a difference (a contested one), it ends with what may explain it, in short lines by wrap().
            if s["difference"]:
                lines.append(wrap(f"Why they may differ: {s['difference']}", 6))

    # "\n".join() puts the lines one under another, as one text.
    return "\n".join(lines)
