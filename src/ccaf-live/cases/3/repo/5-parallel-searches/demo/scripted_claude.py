"""For coordinator/research.py and the tests: the request, and a stand-in for Claude, so the project runs without a key.

It is not Claude, and it says nothing about how well Claude plans. It plays three parts:

  the coordinator   replies in a fixed order: before() and after()
  web-search        searches in the words of its prompt, and reports the first sentence of each source it got
  synthesis         writes one statement per search from the findings it got, and names each region without a source

After the fix the coordinator starts with its two old habits: one search in a reply, and publishing at once. Code answers
both, and the coordinator goes on from there."""

from __future__ import annotations

import json
import re

from claude_env import reply, text, tool_use
from coordinator.coverage import Brief

BRIEF = Brief(
    topic="AI regulation in healthcare",
    areas={"devices": "approval and monitoring of AI medical devices",
           "patient data": "privacy, and patient data that trains an AI",
           "liability": "who pays when an AI is wrong",
           "daily use": "what doctors and nurses must do when they use AI tools"},
    regions=("US", "UK", "EU"))


def start(*names: str):
    """One reply with a search for each of these areas or regions."""
    about = BRIEF.areas | {region: f"{BRIEF.topic}, sources from the {region}" for region in BRIEF.regions}
    return reply("tool_use", *(tool_use(f"search-{name}", "Agent", {
        "subagent_type": "web-search", "covers": name, "prompt": f"Find out: {about[name]}"}) for name in names))


def write_report():
    return reply("tool_use", tool_use("write", "Agent", {
        "subagent_type": "synthesis", "covers": "whole report", "prompt": "Write the report from these findings."}))


def publish():
    return reply("tool_use", tool_use("publish", "publish_report", {}))


def before() -> list:
    return script(*(start(area) for area in BRIEF.areas), write_report(), publish())


def after() -> list:
    return script(start("devices"), start(*BRIEF.areas), write_report(), publish(), start("EU"), write_report(), publish())


def script(*coordinator) -> list:
    """The replies for one client: the coordinator's in this order, the others made from what the program sent."""
    replies = iter(coordinator)

    def claude(**request):
        names = {tool["name"] for tool in request.get("tools", [])}
        if "Agent" in names:
            return next(replies)
        return searcher(request["messages"]) if "search_web" in names else synthesis(request["messages"])
    return [claude] * 60  # more than the program needs


def searcher(messages: list[dict]):
    if len(messages) == 1:
        return reply("tool_use", tool_use("s1", "search_web", {"query": messages[0]["content"].removeprefix("Find out: ")}))
    found = json.loads(messages[-1]["content"][0]["content"])["sources"]
    findings = [{"claim": source["text"].split(". ")[0] + ".", "source_id": source["source_id"]} for source in found]
    return reply("end_turn", text(json.dumps({"findings": findings})))


def synthesis(messages: list[dict]):
    task, findings = messages[0]["content"].split("\n\nFindings:\n")
    regions = re.search(r"each of these regions: (.+)", task)[1].split(", ")
    groups: dict[str, list[dict]] = {}
    for finding in json.loads(findings):
        groups.setdefault(finding["covers"], []).append(finding)
    statements = []
    # One statement per group: its claims joined with spaces, and the source_id of each finding in it.
    for group in groups.values():
        statements.append({"text": " ".join(f["claim"] for f in group), "source_ids": [f["source_id"] for f in group]})
    gaps = []
    # A region is a gap when all() of the findings come from another region.
    every_finding = json.loads(findings)
    for region in regions:
        if all(f["region"] != region for f in every_finding):
            gaps.append({"note": f"I found no {region} sources.", "missing": region})
    return reply("end_turn", text(json.dumps({"statements": statements, "coverage_gaps": gaps})))
