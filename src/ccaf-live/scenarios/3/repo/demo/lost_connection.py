"""For coordinator/pipeline.py: run 1 loses its connection after the first task, run 2 finishes the job."""

import json

from claude_env import reply, text, tool_use
from demo.two_studies import WEB, record


def as_json(data: dict):
    return reply("end_turn", text(json.dumps(data)))


def research(tool: str, tool_input: dict, *found: dict) -> list:
    return [reply("tool_use", tool_use("s1", tool, tool_input)), as_json({"findings": found})]


def connection_lost(**_request):
    raise ConnectionError("connection lost (simulated)")


ROOFS = record("Reflective roofs made top floors 2.1 °C cooler",
               "Reflective paint on 240 roofs lowered top-floor indoor temperature by 2.1 °C in August 2024.", "Eastvale Housing Office",
               "https://example.org/cool-roofs-eastvale", "2024-10-20", "roof_cooling_indoor_c", 2.1, 2024, "240 roofs, indoors")
CENTRES = record("31% of residents over 70 knew their nearest cooling centre", "31% knew where their nearest cooling centre was",
                 "Rivermouth Health Watch", "https://example.com/cooling-centres-survey", "2025-08-05", "other", 31,
                 None, "Survey of 900")  # None: the page doesn't say when the survey was done, so neither does the record
COSTS = record("A tree costs $900 to plant, roof paint $14 per square metre",
               "Roof painting cost $14 per square metre. A street tree cost $900 to plant and $45 a year to water.",
               "City of Eastvale", "https://example.org/docs/eastvale-budget.pdf", "2025-01-15", "other", None, None, None)
POINTS = [
    {"text": "Trees cool streets: 1.6 °C at 14:00 in tree-lined streets, 0.7 °C as a daily city average.", "finding_ids": ["F1", "F2"]},
    {"text": "Reflective roofs cool top floors by 2.1 °C.", "finding_ids": ["F3"]},
    {"text": "Only 31% of residents over 70 knew their nearest cooling centre.", "finding_ids": ["F4"]}]
COST_POINT = {"text": "A street tree costs $900 to plant and $45 a year to water; roof paint costs $14 per square metre.", "finding_ids": ["F5"]}
COST_TASK = {"agent": "document-analysis", "prompt": "Read eastvale-budget.pdf: what do trees and roof paint cost?"}
RUN_1 = [
    as_json({"tasks": [
        {"agent": "web-search", "prompt": "How much do street trees cool the air?"},
        {"agent": "web-search", "prompt": "What do reflective roofs change indoors?"},
        {"agent": "web-search", "prompt": "Do older residents use cooling centres?"}]}),
    *research("search_web", {"query": "street trees air temperature"}, *WEB[:2]),
    connection_lost,
]
RUN_2 = [
    *research("search_web", {"query": "reflective roofs indoor temperature"}, ROOFS),
    *research("search_web", {"query": "cooling centres survey"}, CENTRES),
    as_json({"points": POINTS, "gaps": [COST_TASK]}),
    *research("read_document", {"name": "eastvale-budget.pdf"}, COSTS),
    as_json({"points": [*POINTS, COST_POINT], "gaps": []}),
    as_json({"title": "Cutting summer heat in cities", "sections": [
        {"heading": "What works", "sentences": POINTS[:2]},
        {"heading": "People and cost", "sentences": [POINTS[2], COST_POINT]}]}),
]
