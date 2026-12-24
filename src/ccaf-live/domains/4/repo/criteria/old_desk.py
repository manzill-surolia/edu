"""
D4.1 · The review desk before: a prompt that names no line, and a cut-off that doesn't help

They are kept to compare with the rules on the same pull requests, and the tests hold what each one does wrong. No real
review runs through them. Both sets of findings have the same shape, so the shape can't be what makes the difference.
"""

from __future__ import annotations

from criteria.request import findings_schema, read_findings, review_request

# WRONG: "well written", "best practices" and "matters" are left to Claude, and so is every level. "Be conservative"
# asks for fewer findings without saying which ones.
PROMPT = """You review changes to paydesk, the program with which a bookkeeping office pays its suppliers.
The code should be well written and follow best practices. Be conservative: report only what matters.
Give each finding a level, high, medium or low, by how much it matters."""
CATEGORIES = ["logic", "security", "error_handling", "style", "comments"]


def review(client, pr: str) -> list[dict]:
    response = client.messages.create(**review_request(pr, PROMPT, findings_schema(CATEGORIES, confidence=True)))
    return read_findings(response)


def cut_off(reviews: dict[str, list[dict]], least: float) -> dict[str, list[dict]]:
    # Step 2: The usual repair keeps only findings with a high confidence. WRONG: the number says how sure Claude
    # is, under the same unclear prompt. It can be sure that a name is badly chosen, and be right about it.
    # Nobody has told it that names don't matter here.
    return {pr: [f for f in findings if f["confidence"] >= least] for pr, findings in reviews.items()}
