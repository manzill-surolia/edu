"""For coordinator/decompose.py. The first plan is the classic mistake: three subtopics, all about greenery."""

from claude_env import reply, text, tool_use

SECONDS = {"greenery": 38, "buildings": 31, "streets": 45, "people": 27, "cost": 19}  # pretend times, by area


def agent(block_id: str, area: str, description: str, prompt: str, who: str = "web-search"):
    return tool_use(block_id, "Agent", {"subagent_type": who, "description": description, "prompt": prompt, "area": area})


def worker(tool: str, tool_input: dict, answer: str) -> list:
    """A scripted subagent: one tool call, then its findings."""
    return [reply("tool_use", tool_use("s1", tool, tool_input)), reply("end_turn", text(answer))]


NARROW = reply("tool_use",
               agent("p1", "greenery", "Street trees", "Find how much street trees cool the air."),
               agent("p2", "greenery", "City parks", "Find how much parks cool the streets around them."),
               agent("p3", "greenery", "Tree species", "Find which tree species give the most shade."))
COMPLETE = reply("tool_use",
                 agent("a1", "greenery", "Trees and air temperature",
                       "Find how much street trees cool the air. Report number, method, url, date."),
                 agent("a2", "buildings", "Reflective roofs",
                       "Find what reflective roofs change indoors and outdoors. Report number, method, url, date."),
                 agent("a3", "streets", "Pavement and shade sails",
                       "Compare pale pavement and shade sails. Report number, method, url, date."),
                 agent("a4", "people", "Cooling centres",
                       "Find who knows about and uses cooling centres. Report number, method, url, date."),
                 agent("a5", "cost", "Cost of roofs and trees",
                       "Read eastvale-budget.pdf. Report the cost of trees and of roof painting, with url and date.",
                       "document-analysis"))
SCRIPT = [
    NARROW,
    COMPLETE,
    *worker("search_web", {"query": "street trees air temperature"},
            "40% tree cover: 1.6 °C cooler streets at 14:00 (https://example.org/street-trees-afternoon, 2025-06-12)."),
    *worker("search_web", {"query": "reflective roofs indoor temperature"},
            "2.1 °C cooler top floors, no change in the street (https://example.org/cool-roofs-eastvale, 2024-10-20)."),
    *worker("search_web", {"query": "pale pavement shade sails"},
            "Shade sails: air 0.4 °C cooler. Pale pavement reflects heat onto people (https://example.org/pale-pavement, 2024-11-08)."),
    *worker("search_web", {"query": "cooling centres residents survey"},
            "31% of residents over 70 knew their nearest centre (https://example.com/cooling-centres-survey, 2025-08-05)."),
    *worker("read_document", {"name": "eastvale-budget.pdf"},
            "Tree: $900 to plant, $45 a year to water. Roof paint: $14 per square metre "
            "(https://example.org/docs/eastvale-budget.pdf, 2025-01-15)."),
    reply("end_turn", text("Street trees cooled streets most (1.6 °C), reflective roofs cooled homes most (2.1 °C indoors). Shade sails "
                           "cooled the air by 0.4 °C. Only 31% of older residents knew where a cooling centre was, so tell people as well. "
                           "Costs: $900 per tree, $14 per square metre of roof.")),
]
