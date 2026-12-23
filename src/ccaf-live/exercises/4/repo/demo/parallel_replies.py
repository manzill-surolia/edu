"""For coordinator/parallel.py. The same two briefs, first in two responses, then in one."""

from __future__ import annotations

from claude_env import reply, text, tool_use
from demo.shared import agent_call

QUESTION = "How does fully remote work change output on service desks, and how does it change the mentoring of new starters?"
# The clock for the scripted run. These seconds are made up; only a --live run measures anything real.
SECONDS = {"coordinator turn": 4, "web-search": 20, "document-analyst": 14}

WEB = agent_call("c1", "web-search", "Output on service desks",
                 "Find studies on how fully remote work changes tickets closed per hour. Give source and date.")
DOCS = agent_call("c2", "document-analyst", "Mentoring of new starters",
                  "Read mentoring-review.pdf. Report what it says about feedback for new starters, with the date.")
WEB_WORK = [reply("tool_use", tool_use("w1", "search_web", {"query": "fully remote tickets per hour"})),
            reply("end_turn", text("- 9% more tickets per hour. https://example.com/reports/remote-output, 2024-11-18\n"
                                   "- 6% fewer tickets per hour. https://example.org/data/service-desk-panel, 2025-06-02"))]
DOCS_WORK = [reply("tool_use", tool_use("d1", "read_document", {"name": "mentoring-review.pdf"})),
             reply("end_turn", text("- 20% less written feedback for new starters. mentoring-review.pdf, 2024-09-05"))]
ANSWER = reply("end_turn", text("Two studies disagree on output: 9% more tickets per hour (example.com/reports/remote-output, 2024-11-18) "
                                "and 6% fewer (example.org/data/service-desk-panel, 2025-06-02). New starters received 20% less "
                                "written feedback (mentoring-review.pdf, 2024-09-05)."))
ONE_BY_ONE = [reply("tool_use", WEB), *WEB_WORK, reply("tool_use", DOCS), *DOCS_WORK, ANSWER]
AT_ONCE = [reply("tool_use", WEB, DOCS), *WEB_WORK, *DOCS_WORK, ANSWER]
