"""
For coordinator/pipeline.py. The question has four parts. For one part two studies
disagree, for one there is a single source, and for one the search hangs.
"""

from __future__ import annotations

from claude_env import reply, tool_use
from demo.conflict_replies import BRIEFS, CONFLICT, DOWN, FEEDBACK, KEPT_BOTH, RESIGN, UP
from demo.shared import MENTORING, READ_BOTH, SURVEY, agent_call, as_json

QUESTION = ("What does working from home change: resignations, sick days, output on service desks, and the mentoring of "
            "new starters?")


def slow_search(name: str, args: dict) -> int:
    """Made-up seconds per tool call: a search about sick days never answers in time, everything else takes 5."""
    return 60 if "sick" in args.get("query", "").lower() else 5


SCRIPT = [
    reply("tool_use",  # three briefs that don't depend on each other, in one response
          agent_call("c1", "web-search", "Resignations and sick days",
                     "Two topics, one search each: hybrid work and resignations; working from home and sick days. Return one "
                     "finding per study, with the figure in the excerpt."),
          agent_call("c2", "web-search", "Output on service desks",
                     "One topic: fully remote work and tickets closed per hour. Return one finding per study. If two studies "
                     "disagree, return both and mark the conflict. Say in the claim who was measured."),
          agent_call("c3", "document-analyst", "Survey and mentoring review", BRIEFS[1][1])),
    # c1 finds the trial. Its second search hangs, so it is stopped before it can report.
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"})),
    reply("tool_use", tool_use("w2", "search_web", {"query": "working from home sick days"})),
    reply("tool_use", tool_use("w3", "search_web", {"query": "fully remote tickets per hour"})),
    as_json(findings=[UP, DOWN], conflicts=[CONFLICT]),
    READ_BOTH,
    as_json(findings=[SURVEY, MENTORING], conflicts=[]),
    reply("tool_use", agent_call("c4", "synthesis", "Combine the findings",
                                 "Keep the two service desk studies side by side and say that one measured volunteers. Leave out "
                                 "sick days: that search did not finish.")),
    as_json(statements=[RESIGN, KEPT_BOTH, FEEDBACK]),
    as_json(coverage_gaps=[{"topic": "Sick days", "agent": "web-search",
                            "reason": "The search timed out, so it is unknown whether studies exist."}]),
]
