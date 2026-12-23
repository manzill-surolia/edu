"""
For findings/attribution.py. One finding has a made-up excerpt, and the first draft
of the synthesis loses a source.
"""

from __future__ import annotations

from claude_env import reply, tool_use
from demo.shared import MENTORING, READ_BOTH, RESIGN_TEXT, SURVEY, TRIAL, as_json, finding

QUESTION = "Does working from home change how often staff resign, and how well new starters are mentored?"
BRIEFS = [
    ("web-search", "Find studies on whether working from home changes how often staff resign. Return one finding per study."),
    ("document-analyst", "Read council-staff-survey.pdf and mentoring-review.pdf. Return what they say about resignations and "
                         "about the mentoring of new starters, one finding per claim."),
]

MADE_UP = finding("Mentors prefer to meet in person.", "Most mentors said they would rather meet in person",
                  "mentoring-review.pdf", "2024-09-05")
RESIGN = {"text": RESIGN_TEXT, "finding_ids": ["F1", "F2"]}
FEEDBACK = "New starters in fully remote teams received 20% less written feedback in their first six months."
SCRIPT = [
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"})),
    as_json(findings=[TRIAL], conflicts=[]),
    READ_BOTH,
    as_json(findings=[SURVEY, MENTORING, MADE_UP], conflicts=[]),
    as_json(statements=[RESIGN, {"text": FEEDBACK, "finding_ids": []}]),  # the draft that loses a source
    as_json(statements=[RESIGN, {"text": FEEDBACK, "finding_ids": ["F3"]}]),
]
