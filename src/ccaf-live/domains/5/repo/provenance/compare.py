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


#   Good practice: when sources disagree, keep every figure with its source and date, and let code use the dates to tell a conflict from a change; never let the model pick or average.

#   Bad practice: asking the model for one answer: it may take the newest or average 3.1% and 2.4%, and the reader never learns that the sources disagree.

# part_of(): picks the part of the report in which a question belongs.
#   def part_of(...)         makes a function with this name
#   findings: list[Finding]  input: the findings of one question, in a list
#   -> str                   returns one of the names in PARTS: "contested"
def part_of(findings: list[Finding]) -> str:
    # Step 4:

    # No findings: no paper that was read answers the question, so it is a coverage gap.
    if not findings:
        return "coverage_gaps"

    # If all figures are equal, they are well established only with two sources of their own; with one, it is one source.
    #   {f.value for f in ...}  a set of the figures: equal ones count once
    #   len({...}) == 1         true when all findings have the same figure
    #   origins(findings)       the sources with a figure of their own:
    #                           a paper that repeats another isn't one
    #   A if ... > 1 else B     A with two or more such sources, B with one
    if len({f.value for f in findings}) == 1:
        return "well_established" if len(origins(findings)) > 1 else "one_source"

    # same_time is True when two different figures are less than SAME_TIME (12) months apart: they are about the same time.
    #   combinations(findings, 2)  every pair of findings, each pair once
    #   for a, b in ...            names the two findings of a pair a and b
    #   a.value != b.value         true when the two figures differ
    #   months(a) - months(b)      the months between the data of the two
    #   abs(...) < SAME_TIME       that distance without its sign, under 12
    #   any(...)                   True when at least one pair passes both
    same_time = any(a.value != b.value and abs(months(a) - months(b)) < SAME_TIME for a, b in combinations(findings, 2))

    # Figures for the same time are contested; otherwise they changed over time.
    #   A if same_time else B  A when same_time is True, B when it is False
    return "contested" if same_time else "changed_over_time"
