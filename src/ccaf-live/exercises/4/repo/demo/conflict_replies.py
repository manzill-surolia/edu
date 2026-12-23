"""
For synthesis/conflicts.py. Two studies disagree about output. The web search
subagent marks it, but the first draft quietly picks one of the two numbers.
"""

from __future__ import annotations

from claude_env import reply, tool_use
from demo.shared import MENTORING, READ_BOTH, RESIGN_TEXT, SURVEY, TRIAL, as_json, finding

QUESTION = "What does working from home change: resignations, output on service desks, and the mentoring of new starters?"
# The briefs ask for the figure and for who was measured. Without those, synthesis sees that two numbers differ
# but has nothing to explain it with.
BRIEFS = [
    ("web-search", "Two topics, one search each: hybrid work and resignations; fully remote work and tickets closed per hour. "
                   "Return one finding per study. If two studies disagree, return both and mark the conflict. Put the "
                   "figure in the claim and in the excerpt, and say in the claim who was measured."),
    ("document-analyst", "Read council-staff-survey.pdf and mentoring-review.pdf. Return what they say about resignations and "
                         "about the mentoring of new starters, one finding per claim, with the figure in the excerpt."),
]

UP = finding("Volunteers closed 9% more tickets per hour after moving to fully remote work.",
             "Support agents who moved from the office to fully remote work closed 9% more tickets per hour than before the move",
             "https://example.com/reports/remote-output", "2024-11-18")
DOWN = finding("On 40 service desks, agents assigned to remote work closed 6% fewer tickets per hour.",
               "fully remote agents closed 6% fewer tickets per hour than office agents",
               "https://example.org/data/service-desk-panel", "2025-06-02")
RESIGN = {"text": RESIGN_TEXT, "status": "established", "finding_ids": ["F1", "F4"], "difference": None}
FEEDBACK = {"text": "New starters in fully remote teams received 20% less written feedback in their first six months.",
            "status": "single_source", "finding_ids": ["F5"], "difference": None}
PICKED_ONE = {"text": "Fully remote agents close 9% more tickets per hour.", "status": "established", "finding_ids": ["F2"],
              "difference": None}
KEPT_BOTH = {"text": "Output of fully remote agents: one study found 9% more tickets per hour, another 6% fewer.",
             "status": "contested", "finding_ids": ["F2", "F3"],
             "difference": "The 9% compares volunteers with themselves before the move. The 6% compares remote and office agents whose "
                           "employer chose the location."}
CONFLICT = {"sources": [UP["metadata"]["source"], DOWN["metadata"]["source"]], "difference": KEPT_BOTH["difference"]}
SCRIPT = [
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"}),
          tool_use("w2", "search_web", {"query": "fully remote tickets per hour"})),
    as_json(findings=[TRIAL, UP, DOWN], conflicts=[CONFLICT]),
    READ_BOTH,
    as_json(findings=[SURVEY, MENTORING], conflicts=[]),
    as_json(statements=[RESIGN, PICKED_ONE, FEEDBACK]),  # the draft that quietly picks one of the two numbers
    as_json(statements=[RESIGN, KEPT_BOTH, FEEDBACK]),
]
