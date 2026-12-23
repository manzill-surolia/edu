"""For tools/errors.py: three searches, of which one is answered, one finds nothing, and one never gets an answer."""

from claude_env import reply, text, tool_use

# A search with one of these words gets no answer: the pretend service with death statistics is down, also with
# --live. Not "died" or "dying": they are inside "studied" and "studying".
OUTAGE = {"death", "mortality", "fatal"}
# The request asks about deaths, so with --live Claude's own searches are likely to hit the outage too.
REQUEST = "How well do cities protect older residents in a heatwave, and how many of them die?"
SCRIPT = [
    reply("tool_use", tool_use("a1", "Agent", {
        "subagent_type": "web-search", "description": "Protecting older residents",
        "prompt": "How do cities protect older residents in heat? Cover cooling centres, drinking fountains and heat deaths "
                  "by age. Report numbers with url and date, and say what you couldn't find."})),
    reply("tool_use", tool_use("w1", "search_web", {"query": "cooling centres survey"}),
          tool_use("w2", "search_web", {"query": "drinking fountains"}),
          tool_use("w3", "search_web", {"query": "heat deaths by age"})),
    reply("end_turn", text("31% of 900 residents over 70 knew their nearest cooling centre "
                           "(https://example.com/cooling-centres-survey, 2025-08-05). No pages about drinking fountains. "
                           "The search for heat deaths was not answered.")),
    reply("tool_use", tool_use("a2", "Agent", {
        "subagent_type": "document-analysis", "description": "Ambulance calls instead",
        "prompt": "Read rivermouth-heat-plan.pdf. How many heat-related ambulance calls were there, and in which years? "
                  "Give the url and date."})),
    reply("tool_use", tool_use("d1", "read_document", {"name": "rivermouth-heat-plan.pdf"})),
    reply("end_turn", text("412 calls in summer 2022, 298 in summer 2024 "
                           "(https://example.org/docs/rivermouth-heat-plan.pdf, 2025-02-10).")),
    reply("end_turn", text("Only 31% of residents over 70 knew where their nearest cooling centre was. Heat-related ambulance calls in "
                           "Rivermouth fell from 412 (2022) to 298 (2024); the plan doesn't split them by age. Deaths by age could not "
                           "be checked: the search service did not answer.")),
]
