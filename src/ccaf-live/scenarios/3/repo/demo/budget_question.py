"""For coordinator/loop.py. Note the synthesis prompt: the findings and the budget are written out in it."""

import re

from claude_env import reply, text, tool_use

BUDGET = "$2 million"
REQUEST = f"How should Rivermouth cut summer heat? We can spend {BUDGET} a year. Check the evidence and our heat plan."
# With --live Claude words the prompts itself, so accept $2M, 2 million dollars and $2,000,000 too (but not $1.2 million).
MENTIONS_BUDGET = re.compile(r"\$\s?2(\.0+)?\s?(m|mn|million)\b|(?<![\d.,])2(\.0+)?[\s-]million\b|(?<![\d.,])2,000,000\b", re.I)

TREES = ("Streets with 40% tree cover were 1.6 °C cooler at 14:00 in July 2024, sensors at 2 m "
         "(https://example.org/street-trees-afternoon, 2025-06-12). Reflective roofs: 2.1 °C cooler indoors on the top "
         "floor, no measurable change in the street (https://example.org/cool-roofs-eastvale, 2024-10-20).")
PLAN = ("The plan costs $1.8 million a year, $1.1 million of it for street trees "
        "(https://example.org/docs/rivermouth-heat-plan.pdf, 2025-02-10).")
SCRIPT = [
    reply("tool_use", text("I'll look at the evidence and at your plan."),
          tool_use("a1", "Agent", {"subagent_type": "web-search", "description": "Evidence on trees and roofs",
                                   "prompt": "Find measured cooling from street trees and from reflective roofs in cities. For each "
                                             "number give how it was measured, the url and the publication date."}),
          tool_use("a2", "Agent", {"subagent_type": "document-analysis", "description": "Cost of the heat plan",
                                   "prompt": "Read rivermouth-heat-plan.pdf. What does the plan cost a year, and on what? Give "
                                             "exact numbers with the document's url and date."})),
    reply("tool_use", tool_use("w1", "search_web", {"query": "street trees reflective roofs temperature"})),
    reply("end_turn", text(TREES)),
    reply("tool_use", tool_use("d1", "read_document", {"name": "rivermouth-heat-plan.pdf"})),
    reply("end_turn", text(PLAN)),
    reply("tool_use",
          tool_use("a3", "Agent", {"subagent_type": "synthesis", "description": "Weigh the options",
                                   "prompt": f"Which options fit a city budget of {BUDGET} a year? Keep every url and date.\n"
                                             f"<findings>\n{TREES}\n{PLAN}\n</findings>"})),
    reply("tool_use", tool_use("v1", "verify_fact", {"url": "https://example.org/docs/rivermouth-heat-plan.pdf",
                                                     "value": "$1.8 million"})),
    reply("end_turn", text("Trees cool the street, roofs cool homes. The current plan leaves $0.2 million of the $2 million, which "
                           "could go to roofs. Sources as given in the findings.")),
    reply("end_turn", text("Keep the street trees (1.6 °C cooler streets, https://example.org/street-trees-afternoon) and put the "
                           "unspent $0.2 million into reflective roofs for top-floor homes (2.1 °C cooler indoors, "
                           "https://example.org/cool-roofs-eastvale). Your plan now costs $1.8 million "
                           "(https://example.org/docs/rivermouth-heat-plan.pdf).")),
]
