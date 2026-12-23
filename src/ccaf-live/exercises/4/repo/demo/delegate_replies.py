"""
For coordinator/delegate.py. The coordinator's first synthesis brief says "the
findings above", which a subagent can't see.
"""

from __future__ import annotations

from claude_env import reply, text, tool_use
from demo.shared import DOCUMENTS_REPORT, READ_BOTH, agent_call

QUESTION = "Does working from home change how often staff resign, and how well new starters are mentored?"


def brief_with_findings(**request):
    """What a good coordinator does: copy the reports it received into the synthesis brief."""
    results = [r for m in request["messages"] if m["role"] == "user" and isinstance(m["content"], list) for r in m["content"]]
    reports = "\n".join(r["content"] for r in results if not r["is_error"])
    return reply("tool_use", agent_call("c4", "synthesis", "Combine the findings",
                                        f"Question: {QUESTION}\nFindings:\n{reports}\nAnswer in two sentences, keeping sources and dates."))


ANSWER = ("Staff who work at home two or more days a week resign less often: 28% less in a trial of two days a week "
          "at home (example.org/studies/hybrid-trial, 2025-03-10), 25% less in a staff survey that counted two days or more "
          "(council-staff-survey.pdf, 2025-01-20). New starters in fully remote teams received 20% less written feedback "
          "(mentoring-review.pdf, 2024-09-05).")
SCRIPT = [
    reply("tool_use", agent_call("c1", "web-search", "Studies on resignations",
                                 "Find studies on whether working from home changes how often staff resign. Give source and date.")),
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"})),
    reply("end_turn", text("- Two days a week at home: 28% fewer resignations in a randomised trial of 900 staff. "
                           "https://example.org/studies/hybrid-trial, 2025-03-10")),
    reply("tool_use", agent_call("c2", "document-analyst", "Internal survey and review",
                                 "Read council-staff-survey.pdf and mentoring-review.pdf. Report what they say about resignations and "
                                 "the mentoring of new starters. Give file name and date.")),
    READ_BOTH,
    DOCUMENTS_REPORT,
    reply("tool_use", agent_call("c3", "synthesis", "Combine the findings", "Combine the findings above into a short answer.")),
    brief_with_findings,
    reply("end_turn", text(ANSWER)),  # the synthesis subagent
    reply("end_turn", text(ANSWER)),  # the coordinator, passing it on
]
