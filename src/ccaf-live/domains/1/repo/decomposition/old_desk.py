"""
The audit desk as it was: two versions, each splitting a job wrongly.

Kept to compare with decomposition/audit_desk.py on the same jobs.
  - The tests hold what each one does wrong. No real job runs through.
  - Each files its result under the name today's desk uses,
    so the two can be compared in the backend.
"""

from __future__ import annotations

from backend import audit_files, store
from decomposition.file_review import BETWEEN, DESK, INSIDE, ask, not_read, points_format, waiting
from decomposition.open_question import Investigation, dollars, step_name

ALL_AT_ONCE = f"""You check the documents of one claim file {DESK}.

{INSIDE}

{BETWEEN} No points is a good answer when there are none."""

# WRONG: written before anybody saw a number. Whatever a step finds, the next one stays the same.
FIXED_PLAN = (("storm", "claims"), ("storm", "invoices"), ("water", "claims"))


def all_at_once(client, claim_id: str) -> str:
    """Today's instructions, word for word. WRONG: all documents and both kinds of check share one request."""
    documents = audit_files.claim_file(claim_id)["documents"]
    message = "\n\n".join(audit_files.as_text(name, document) for name, document in documents.items())
    other = {"anyOf": [{"type": "string", "enum": [*documents]}, {"type": "null"}], "description": "null for a point inside one document"}
    answer = ask(client, ALL_AT_ONCE, message, points_format(documents, against=other))
    points = answer["points"] if answer else not_read(documents, "not read yet")
    store.file_audit(claim_id, {"points": points, "calls": 1, "waits": waiting(documents, points)})
    return same_line(claim_id)


def fixed_plan(client) -> str:
    """Three steps, one after the other. The answer is outside of all three, and no step can lead to it."""
    desk = Investigation(client)
    desk.open = list(FIXED_PLAN)
    for step in FIXED_PLAN:
        desk.look(step)
    desk.file(None)
    return "; ".join(f"{step_name(step)}: {dollars(found['explains'])}" for step, found in desk.found.items())


def same_line(claim_id: str) -> str:
    """The check for one pattern: labour lines without hours.

    Which invoices have one, and which of them were asked about?
      - A search finds this one because the page knows what to look for.
      - Claude gets the instructions, not this list.
    """
    documents = audit_files.claim_file(claim_id)["documents"]
    there = [(name, number) for name, document in documents.items()
             for number, (line, _) in enumerate(document["lines"], 1) if line == "Labour"]
    points = [(p["document"], p["line"]) for p in store.AUDITS[claim_id]["points"]]
    asked = [name for name, number in there if (name, number) in points]
    passed = [name for name, number in there if (name, number) not in points]
    return f"labour without hours: asked about on {', '.join(asked) or 'none'}; passed on {', '.join(passed) or 'none'}"
