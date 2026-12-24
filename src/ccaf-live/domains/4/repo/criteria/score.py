"""
D4.1 · Counts: which findings are problems, which are not, and what was missed

It compares findings with backend/decisions.py, where the team wrote down what is a problem. No Claude is needed for that,
and no finding is taken at its word. The share of the findings that are problems is the precision of a review.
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
    # Step 1: Measure before you change a prompt. Every finding is held against what the team decided, and the
    # problems that nobody reported count too. "Fewer comments" alone could also mean that more was missed.
    total = Score()
    for pr, findings in reviews.items():
        for finding in findings:
            decision = decision_for(pr, finding)
            total.posted += 1
            if decision is None:
                total.undecided.append(finding)
            elif decision["problem"]:
                total.found.setdefault(decision["problem"], (finding, decision))
            else:
                total.no_problem.append((finding, decision["why"]))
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
