"""For provenance/claims.py: two studies that disagree about trees, and one record with a rewritten quote."""

import json

from claude_env import reply, text, tool_use

TASKS = [
    ("web-search", "How much do street trees and pale pavement lower temperature in cities?"),
    ("document-analysis", "How did heat-related ambulance calls change in Rivermouth? One finding per year."),
]


def record(claim, excerpt, source_name, url, published, measure, value, data_year, method) -> dict:
    return dict(claim=claim, excerpt=excerpt, source_name=source_name, url=url, published=published,
                measure=measure, value=value, data_year=data_year, method=method)


PLAN = ("City of Rivermouth", "https://example.org/docs/rivermouth-heat-plan.pdf", "2025-02-10", "ambulance_calls")
WEB = [
    record("Tree-lined streets were 1.6 °C cooler", "Streets with 40% tree cover were 1.6 °C cooler than streets with less than 10%.",
           "Northfield Climate Lab", "https://example.org/street-trees-afternoon", "2025-06-12", "tree_cooling_air_c", 1.6, 2024,
           "Sensors 2 m above the pavement, 14:00, 12 districts"),
    record("More tree cover lowers the city average by 0.7 °C", "lowers the city-wide air temperature by 0.7 °C, averaged over a full day",
           "Harbour University Urban Group", "https://example.com/trees-city-average", "2025-03-03", "tree_cooling_air_c", 0.7, 2024,
           "Estimate from satellite and station data, whole city, 24 hours"),
    # The source says the SURFACE was 5 °C cooler. This record turns that into air temperature and rewrites the quote.
    record("Pale pavement cools the air by 5 °C", "The air above pale pavement was 5 °C cooler",
           "Rivermouth Streets Department", "https://example.org/pale-pavement", "2024-11-08", "pavement_cooling_c", 5, 2024, "15:00"),
]
DOCUMENT = [record(f"{calls} heat-related ambulance calls in summer {year}", f"{calls} in summer {year}", *PLAN, calls, year, "City count")
            for calls, year in ((412, 2022), (298, 2024))]
CALLS = {"text": "Heat-related ambulance calls in Rivermouth fell from 412 in summer 2022 to 298 in summer 2024.", "finding_ids": ["F3", "F4"]}

# Draft 1 quietly picks the bigger number and leaves the other out. The check in provenance/conflicts.py catches it.
DRAFT_1 = {"established": [{"text": "Street trees cool cities by 1.6 °C.", "finding_ids": ["F1"]}, CALLS], "contested": []}
DRAFT_2 = {"established": [CALLS], "contested": [{
    "topic": "How much street trees cool the air",
    "positions": [{"finding_id": "F1", "text": "1.6 °C cooler in tree-lined streets at 14:00"},
                  {"finding_id": "F2", "text": "0.7 °C cooler on average across the city over 24 hours"}],
    "why_they_differ": "One measured single streets at the hottest time of day, the other a whole-city daily average."}]}
SCRIPT = [
    reply("tool_use", tool_use("w1", "search_web", {"query": "street trees air temperature"}),
          tool_use("w2", "search_web", {"query": "pale pavement"})),
    reply("end_turn", text(json.dumps({"findings": WEB}))),
    reply("tool_use", tool_use("d1", "read_document", {"name": "rivermouth-heat-plan.pdf"})),
    reply("end_turn", text(json.dumps({"findings": DOCUMENT}))),
    reply("end_turn", text(json.dumps(DRAFT_1))),
    reply("end_turn", text(json.dumps(DRAFT_2))),
]
