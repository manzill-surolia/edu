"""
Counts: which findings are problems, which are not, and what was missed.

Compares findings with backend/decisions.py, the team's decisions.
  - No Claude is needed, and no finding is taken at its word.
  - The share of findings that are problems is the review's precision.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.decisions import DECISIONS


@dataclass
class Score:
    """One review, or several added up."""
    posted: int = 0
    no_problem: list[tuple[dict, str]] = field(default_factory=list)  # a finding, and why the team dismissed it
    undecided: list[dict] = field(default_factory=list)  # nobody has decided on this line: a person has to look
    found: dict[str, tuple[dict, dict]] = field(default_factory=dict)  # a problem -> (its finding, the decision)
    missed: list[str] = field(default_factory=list)

    @property
    def right_level(self) -> int:
        return sum(finding["level"] == decision["level"] for finding, decision in self.found.values())

    @property
    def problems(self) -> int:
        return len(self.found) + len(self.missed)


def decision_for(pr: str, finding: dict) -> dict | None:
    """What the team decided about a finding: its line must fit, and for a problem its category too."""
    here = [d for d in DECISIONS.get(pr, []) if d["file"] == finding["file"] and finding["line"] in d["lines"]]
    problem = next((d for d in here if d["problem"] and finding["category"] in d["categories"]), None)
    return problem or next((d for d in here if not d["problem"]), None)


def score(reviews: dict[str, list[dict]]) -> Score:
    # Step 1: Measure the reviews first, so you can see if a new prompt will improve precision and reduce false positives.
    #
    #   A false positive is a comment about something that is no problem, like "dueInvoices should be due_invoices" on a line the team is happy with. Fewer comments alone prove nothing: the review could simply have missed more real problems, such as a database that is never closed.
    #
    #   Good practice: before changing a review prompt, score its comments against your team's own decisions, counting false positives and missed problems.
    #   Bad practice: judging a new prompt by fewer comments: it can look better only because it now misses real problems too.
    #
    #   So every review is held against what the team itself decided about each line, before any prompt is changed: score(reviews) counts the comments, the false positives and the problems missed.
    total = Score()
    for pr, findings in reviews.items():
        for finding in findings:
            # decision_for(pr, finding) looks up what the team decided about this file and line in backend/decisions.py.
            decision = decision_for(pr, finding)
            total.posted += 1
            if decision is None:
                # No decision of the team fits this line and category, so a person has to look: it counts neither way.
                total.undecided.append(finding)
            elif decision["problem"]:
                # A real problem, found: it is kept once, with the team's decision and its level.
                total.found.setdefault(decision["problem"], (finding, decision))
            else:
                # A false positive: the team said it is no problem, and why.
                total.no_problem.append((finding, decision["why"]))
        # The problems the team knows of that no finding named count as missed, so a quiet review can't look good.
        total.missed += [d["problem"] for d in DECISIONS.get(pr, []) if d["problem"] and d["problem"] not in total.found]
    return total


def by_category(reviews: dict[str, list[dict]]) -> dict[str, tuple[int, int]]:
    """{category: (posted, no problem)}. One number for everything would hide where the noise comes from."""
    counts: dict[str, tuple[int, int]] = {}
    dismissed = [id(finding) for finding, _ in score(reviews).no_problem]
    for finding in (f for findings in reviews.values() for f in findings):
        posted, noise = counts.get(finding["category"], (0, 0))
        counts[finding["category"]] = (posted + 1, noise + (id(finding) in dismissed))
    return counts
