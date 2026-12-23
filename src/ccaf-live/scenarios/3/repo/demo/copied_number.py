"""For tools/scoped.py. The third finding is wrong on purpose (the plan says 298): a copying mistake to catch."""

import json

from claude_env import reply, text, tool_use

QUESTION = "Which measures work, and do older residents get help?"
HEAT_PLAN = "https://example.org/docs/rivermouth-heat-plan.pdf"
SURVEY = "https://example.com/cooling-centres-survey"
FINDINGS = [
    {"claim": "Streets with 40% tree cover were 1.6 °C cooler", "url": "https://example.org/street-trees-afternoon"},
    {"claim": "Reflective roofs made top floors 2.1 °C cooler", "url": "https://example.org/cool-roofs-eastvale"},
    {"claim": "Ambulance calls fell from 412 to 289", "url": HEAT_PLAN},
]
WORKS = (f"Trees cool streets by 1.6 °C ({FINDINGS[0]['url']}), reflective roofs cool top floors by 2.1 °C "
         f"({FINDINGS[1]['url']}). Ambulance calls fell from 412 to 298 ({HEAT_PLAN}).")
SCRIPT = [
    reply("tool_use", tool_use("v1", "verify_fact", {"url": FINDINGS[0]["url"], "value": "1.6 °C"}),
          tool_use("v2", "verify_fact", {"url": FINDINGS[1]["url"], "value": "2.1 °C"}),
          tool_use("v3", "verify_fact", {"url": HEAT_PLAN, "value": "289"})),
    reply("tool_use", tool_use("v4", "verify_fact", {"url": HEAT_PLAN, "value": "298"})),
    reply("end_turn", text(json.dumps({
        "draft": f"{WORKS} The finding said 289; corrected.",
        "open_questions": ["Do residents over 70 know where their nearest cooling centre is?"]}))),
    reply("tool_use", tool_use("w1", "search_web", {"query": "cooling centres older residents survey"})),
    reply("end_turn", text(f"31% of 900 residents over 70 knew ({SURVEY}, 2025-08-05).")),
    reply("tool_use", tool_use("v5", "verify_fact", {"url": SURVEY, "value": "31%"})),
    reply("end_turn", text(json.dumps({
        "draft": f"{WORKS} But the help for older residents is not well known: only 31% of 900 residents over 70 knew their "
                 f"nearest cooling centre ({SURVEY}).",
        "open_questions": []}))),
]
