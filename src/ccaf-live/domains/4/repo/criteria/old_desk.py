"""
The review desk before: a vague prompt, and a cut-off that doesn't help.

Kept to compare with the rules on the same pull requests.
  - No real review runs through them; the tests hold what's wrong.
  - Both give findings of the same shape,
    so the shape can't be what makes the difference.
"""

from __future__ import annotations

from criteria.request import findings_schema, read_findings, review_request

# WRONG: "well written", "best practices", "matters" are left to the model.
#   - So is every level.
#   - "Be conservative" asks for fewer findings without saying which ones.
PROMPT = """You review changes to paydesk, the program with which a bookkeeping office pays its suppliers.
The code should be well written and follow best practices. Be conservative: report only what matters.
Give each finding a level, high, medium or low, by how much it matters."""
CATEGORIES = ["logic", "security", "error_handling", "style", "comments"]

# Names for the types below, from the inside out.
# One finding: what the model reports about one line of a change.
Finding = dict

# Several findings, in a list.
Findings = list[Finding]

# Each pull request -> its findings: {"PR-61": [finding, finding]}
Reviews = dict[str, Findings]


def review(client, pr: str) -> list[dict]:
    response = client.messages.create(**review_request(pr, PROMPT, findings_schema(CATEGORIES, confidence=True)))
    return read_findings(response)


#   Good practice: tell the model which kinds of problem to report and which to skip, with an example of each, instead of general words like "be conservative".

#   Bad practice: dropping findings below a confidence cut-off, as cut_off does: the model can be very sure of a comment the team doesn't want, so the noise stays.

# cut_off(): keeps only the findings that the model was sure enough of.
#   def cut_off(...)  makes a function with this name
#   reviews: Reviews  input: each pull request -> its findings
#   least: float      input: the lowest confidence that stays, such as 0.8
#   -> Reviews        returns the same pull requests, with the findings left
def cut_off(reviews: Reviews, least: float) -> Reviews:
    # Step 2:

    # We start an empty dict for the pull requests and the findings that stay.
    kept = {}

    # We go through each pull request with its findings.
    #   reviews.items()  each pull request with its findings
    #   pr, findings     fills two names: "PR-61" and its list of findings
    for pr, findings in reviews.items():
        # We start an empty list for this pull request's findings that the model was sure enough of.
        sure = []

        # We go through the findings of this pull request one by one.
        for finding in findings:
            # The mistake: a finding stays when its confidence is least (0.8) or more, so 0.95 stays and 0.6 goes, though confidence says nothing about what the team wants.
            if finding["confidence"] >= least:
                sure.append(finding)

        # We store the list in kept under the pull request's key (kept[pr]), even when it is empty, so no pull request is lost.
        kept[pr] = sure

    # We return the same pull requests, with the findings left.
    return kept
