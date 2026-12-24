"""
The review desk before: a vague prompt, and a cut-off that doesn't help.

Kept to compare with the rules on the same pull requests.
  - No real review runs through them; the tests hold what's wrong.
  - Both give findings of the same shape,
    so the shape can't be what makes the difference.
"""

from __future__ import annotations

from criteria.request import findings_schema, read_findings, review_request

# WRONG: "well written", "best practices" and "matters" are left to Claude.
#   - So is every level.
#   - "Be conservative" asks for fewer findings without saying which ones.
PROMPT = """You review changes to paydesk, the program with which a bookkeeping office pays its suppliers.
The code should be well written and follow best practices. Be conservative: report only what matters.
Give each finding a level, high, medium or low, by how much it matters."""
CATEGORIES = ["logic", "security", "error_handling", "style", "comments"]


def review(client, pr: str) -> list[dict]:
    response = client.messages.create(**review_request(pr, PROMPT, findings_schema(CATEGORIES, confidence=True)))
    return read_findings(response)


#   Good practice: tell the model which kinds of problem to report and which to skip, with an example of each, instead of general words like "be conservative".

#   Bad practice: dropping findings below a confidence cut-off, as cut_off does: the model can be very sure of a comment the team doesn't want, so the noise stays.

def cut_off(reviews: dict[str, list[dict]], least: float) -> dict[str, list[dict]]:
    # Step 2:

    return {pr: [f for f in findings if f["confidence"] >= least] for pr, findings in reviews.items()}
