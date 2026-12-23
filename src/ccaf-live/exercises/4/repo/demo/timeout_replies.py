"""
For errors/coverage.py. The second web search hangs, and the scripted coordinator
reports the topic it couldn't cover.
"""

from __future__ import annotations

import json

from claude_env import reply, text, tool_use
from demo.shared import DOCUMENTS_REPORT, READ_BOTH, RESIGN_TEXT, agent_call

QUESTION = ("Three topics: (1) hybrid work and resignations, (2) fully remote work and tickets closed per hour, "
            "(3) mentoring of new starters in remote teams. What is known about each? Look on the web for topics 1 and 2, "
            "and in council-staff-survey.pdf and mentoring-review.pdf for topics 1 and 3.")


class SlowSearch:
    """Made-up seconds per tool call: the first web search answers in 6, every later one in this run would need 60."""

    def __init__(self):
        self.searches = 0

    def __call__(self, name: str, args: dict) -> int:
        if name != "search_web":
            return 0
        self.searches += 1
        return 6 if self.searches == 1 else 60


REPORT = {
    "statements": [
        {"text": RESIGN_TEXT,
         "sources": ["https://example.org/studies/hybrid-trial", "council-staff-survey.pdf"]},
        {"text": "New starters in fully remote teams received 20% less written feedback.", "sources": ["mentoring-review.pdf"]}],
    "coverage_gaps": [{"topic": "Fully remote work and tickets closed per hour", "agent": "web-search",
                       "reason": "The search timed out, so it is unknown whether studies exist."}]}
SCRIPT = [
    reply("tool_use",
          agent_call("c1", "web-search", "Resignations and output",
                     "Two topics, one search each: hybrid work and resignations; fully remote work and tickets closed per hour."),
          agent_call("c2", "document-analyst", "Survey and mentoring review",
                     "Read council-staff-survey.pdf (resignations) and mentoring-review.pdf (new starters). Give source and date.")),
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"})),
    reply("tool_use", tool_use("w2", "search_web", {"query": "fully remote tickets per hour"})),
    READ_BOTH,
    DOCUMENTS_REPORT,
    reply("end_turn", text(json.dumps(REPORT))),
]
