"""
Counts: which findings are problems, which are not, and what was missed.

Compares findings with backend/decisions.py, the team's decisions.
  - No Claude is needed, and no finding is taken at its word.
  - The share of findings that are problems is the review's precision.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.decisions import DECISIONS

# Names for the types below, from the inside out.
# One finding: what the model reports about one line of a change.
Finding = dict

# Several findings, in a list.
Findings = list[Finding]

# Each pull request -> its findings: {"PR-61": [finding, finding]}
Reviews = dict[str, Findings]

# One decision of the team about some lines (backend/decisions.py).
Decision = dict

# A finding that is no problem, and why: (finding, "only a name")
Dismissed = tuple[Finding, str]

# A problem that was found: (its finding, the team's decision)
Found = tuple[Finding, Decision]

# The counts of one category: (posted, no problem), such as (3, 2)
Counts = tuple[int, int]


@dataclass
class Score:
    """One review, or several added up."""
    posted: int = 0
    no_problem: list[Dismissed] = field(default_factory=list)  # a finding, and why the team dismissed it
    undecided: list[dict] = field(default_factory=list)  # nobody has decided on this line: a person has to look
    found: dict[str, Found] = field(default_factory=dict)  # a problem -> (its finding, the decision)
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


#   Good practice: before changing a review prompt, score its comments against your team's own decisions, counting false positives and missed problems.

#   Bad practice: judging a new prompt by fewer comments: it can look better only because it now misses real problems too.

# score(): counts the findings of reviews against the team's decisions.
#   def score(...)    makes a function with this name
#   reviews: Reviews  input: each pull request -> its findings
#   -> Score          returns one Score that adds up all the reviews
def score(reviews: Reviews) -> Score:
    # Step 1:

    # We start an empty Score that adds up every review.
    total = Score()

    # We go through each pull request and its findings.
    #   reviews.items()  gives each key of the dict with its value
    #   pr, findings     fills two names: "PR-61" and its list of findings
    for pr, findings in reviews.items():
        # We go through the findings of this pull request one by one.
        for finding in findings:
            # decision_for(pr, finding) looks up what the team decided about this file and line in backend/decisions.py.
            decision = decision_for(pr, finding)

            # Every finding counts as posted, whatever the team decided.
            total.posted += 1

            # We sort the finding by the decision: none, a real problem, or no problem.
            if decision is None:
                # No decision of the team fits this line and category, so a person has to look: it counts neither way.
                total.undecided.append(finding)
            elif decision["problem"]:
                # A real problem, found: it is kept once, with the team's decision and its level.
                #   total.found          the dict of the problems found
                #   .setdefault(k, v)    stores v under k only if k is new
                #   decision["problem"]  k: "the last invoice is never paid"
                #   (finding, decision)  v: the two together, as a tuple
                total.found.setdefault(decision["problem"], (finding, decision))
            else:
                # A false positive: the team said it is no problem, and why.
                total.no_problem.append((finding, decision["why"]))

        # We go through the team's decisions on this pull request, to find the problems that no finding named.
        #   DECISIONS.get(pr, [])  the decisions on this pull request;
        #                          [] when the team made none
        for team_decision in DECISIONS.get(pr, []):
            # If the decision dismissed the line (its problem is None), there is nothing to miss, so we go on to the next decision (continue).
            if not team_decision["problem"]:
                continue

            # If a finding already hit this problem, it is in total.found and isn't missed, so we go on to the next decision (continue).
            if team_decision["problem"] in total.found:
                continue

            # No finding named this problem, so it counts as missed and a quiet review can't look good: we append its name to total.missed.
            total.missed.append(team_decision["problem"])

    # We return the Score of all the reviews together.
    return total


def by_category(reviews: Reviews) -> dict[str, Counts]:
    """{category: (posted, no problem)}. One number for everything would hide where the noise comes from."""
    counts: dict[str, Counts] = {}
    dismissed = [id(finding) for finding, _ in score(reviews).no_problem]
    for finding in (f for findings in reviews.values() for f in findings):
        posted, noise = counts.get(finding["category"], (0, 0))
        counts[finding["category"]] = (posted + 1, noise + (id(finding) in dismissed))
    return counts
