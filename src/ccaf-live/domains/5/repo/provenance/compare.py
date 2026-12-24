"""What the figures for one question say together.

Agreed, contested, changed over time, one source, or nothing.
  - Code compares: values, dates and names compare exactly.
  - Why two sources differ is for Claude to describe,
    and for people to judge.
"""

from __future__ import annotations

from itertools import combinations

from errors.error_form import one_line
from provenance.read_paper import Finding

PARTS = {
    "well_established": "two or more independent sources agree",
    "contested": "different figures for the same time",
    "changed_over_time": "different figures for different times",
    "one_source": "one source, and nobody who has measured it too",
    "coverage_gaps": "no paper that was read answers it",
}
SAME_TIME = 12  # months. Figures that are closer together than this are about the same time


def months(f: Finding) -> int:
    """When the data are from. If the paper doesn't say it, the day of the paper has to do."""
    year, month = (f.measured or f.published).split("-")[:2]
    return 12 * int(year) + int(month)


def origins(findings: list[Finding]) -> set[str]:
    """The sources that have these figures on their own. A paper that repeats another one is no second source."""
    name = lambda words: one_line(words).casefold().removeprefix("the ")
    taken_from = {name(f.source): name(f.repeats) for f in findings if f.repeats}
    found = set()
    for f in findings:
        at, seen = name(f.source), set()
        while at in taken_from and at not in seen:  # A repeats B, and B repeats C
            seen.add(at)
            at = taken_from[at]
        found.add(min(seen) if at in seen else at)  # papers that only name each other are one source
    return found


def part_of(findings: list[Finding]) -> str:
    """The part of the report in which a question belongs."""
    # Step 4: Keep conflicting values included and explicitly annotated: sort each question's figures, let none win.
    #
    #   Two credible sources can give different figures: the Rate Portal Index says savings pay 3.1%, State Bulletin 7 says 2.4%. Picking one, the newest or an average would hide the doubt; and figures from different years are no conflict, as long as dates keep temporal differences from being misinterpreted as contradictions.
    #
    #   Good practice: when sources disagree, keep every figure with its source and date, and let code use the dates to tell a conflict from a change; never let Claude pick or average.
    #   Bad practice: asking Claude for one answer: it may take the newest or average 3.1% and 2.4%, and the reader never learns that the sources disagree.
    #
    #   So code puts each question into one part of the report, by values, dates and sources, and none of the figures wins: part_of(findings) returns the part.
    # No finding at all: the question is a coverage gap, and the report says so.
    if not findings:
        return "coverage_gaps"
    # Equal figures are well established only with two sources of their own: origins(findings) counts a paper that repeats another as no second one.
    if len({f.value for f in findings}) == 1:
        return "well_established" if len(origins(findings)) > 1 else "one_source"
    # Different figures less than SAME_TIME (12) months apart, by months(f), are about the same time: contested; otherwise they changed over time.
    same_time = any(a.value != b.value and abs(months(a) - months(b)) < SAME_TIME for a, b in combinations(findings, 2))
    return "contested" if same_time else "changed_over_time"
