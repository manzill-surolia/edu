"""
S3.4 · Keep the source on every claim, and both sides of a conflict
Scenario 3 · Multi-Agent Research System

WHAT THE EXAM TESTS
  - Subagents return findings as records: claim, exact excerpt, source name, url, date. Prose summaries lose track
    of which source said what.
  - When credible sources disagree, the report keeps both values with their sources and says how each was measured.
  - Dates matter: two different numbers from 2022 and 2024 may be a change over time, not a contradiction.

EXAM TRAP
  Averaging the two numbers, or keeping the newer or "more reliable" one. That hides the disagreement from the
  reader. Mark it, keep both, and explain the difference in method.

RUN
  python 04_claims_and_conflicts.py          scripted replies, no key needed
  python 04_claims_and_conflicts.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json
from itertools import combinations

from claude_env import get_client, reply, text, tool_use
from team import SUBAGENTS, AgentStopped, json_format, obj, run_agent, source_at

TEXT = {"type": "string"}
# Step 1: The record every research subagent must return. The source travels with each single claim, not as a
# list at the end. data_year and method are what later tells a real conflict from a different measurement.
FINDINGS = json_format(findings={"type": "array", "items": obj(
    claim=TEXT,
    excerpt={"type": "string", "description": "Copied word for word from the source, no changes"},
    source_name=TEXT, url=TEXT,
    published={"type": "string", "description": "YYYY-MM-DD, as given by the source"},
    measure={"type": "string", "enum": ["tree_cooling_air_c", "roof_cooling_indoor_c", "pavement_cooling_c", "ambulance_calls", "other"]},
    value={"type": ["number", "null"]},
    data_year={"type": ["integer", "null"], "description": "Year the data describes; null if the source doesn't say"},
    method={"type": ["string", "null"], "description": "How, where and when it was measured"})})

REPORT = json_format(
    established={"type": "array", "description": "Points no finding contradicts", "items": obj(
        text=TEXT, finding_ids={"type": "array", "items": TEXT})},
    contested={"type": "array", "description": "Points where findings disagree. One position per finding, never merged", "items": obj(
        topic=TEXT, positions={"type": "array", "items": obj(finding_id=TEXT, text=TEXT)},
        why_they_differ={"type": "string", "description": "Difference in method or scope, or 'unknown'"})})


def problem_with(finding: dict) -> str | None:
    # Step 2: Check each record against its source in code. An excerpt that isn't in the source, or a date that
    # doesn't match, means the claim can't be trusted, however good it sounds.
    source = source_at(finding["url"])
    if source is None:
        return "unknown url"
    if finding["published"] != source["published"]:
        return "the date is not the source's date"
    return None if finding["excerpt"] and finding["excerpt"] in source["text"] else "the excerpt is not in the source"


def compare(findings: dict[str, dict]) -> tuple[list, list]:
    # Step 3: Compare findings that measure the same thing. Two known, different years: a change over time, not a
    # contradiction. Otherwise, different values from two sources are a conflict to keep. Two values from one
    # source describe different things in it (pale pavement and shade sails, say), so they are no conflict.
    conflicts, changes = [], []
    for (a, fa), (b, fb) in combinations(findings.items(), 2):
        if fa["measure"] == fb["measure"] != "other" and None not in (fa["value"], fb["value"]) and fa["value"] != fb["value"]:
            if None not in (fa["data_year"], fb["data_year"]) and fa["data_year"] != fb["data_year"]:
                changes.append([a, b])
            elif fa["url"] != fb["url"]:
                conflicts.append([a, b])
    return conflicts, changes


def report_problems(report: dict, findings: dict, conflicts: list) -> list[str]:
    contested = [{p["finding_id"] for p in c["positions"]} for c in report["contested"]]
    stated = {i for e in report["established"] for i in e["finding_ids"]}
    used = stated.union(*contested)
    problems = [f"{a} and {b} disagree: keep both under one contested topic" for a, b in conflicts
                if not any({a, b} <= ids for ids in contested)]
    disputed = {i for pair in conflicts if any(set(pair) <= ids for ids in contested) for i in pair}
    problems += [f"{i} is contested: take it out of the established points" for i in sorted(disputed & stated)]
    problems += [f"{i} is not in the report" for i in findings if i not in used]
    return problems + [f"{i} is not a finding" for i in sorted(used - set(findings))]


def write_report(client, findings: dict, conflicts: list, changes: list) -> dict:
    problems: list[str] = []
    for attempt in (1, 2, 3):
        # Step 4: Synthesis gets the full records, plus what the comparison found, and refers to findings by id.
        prompt = ("Write the conclusions from these findings. Use every finding.\n"
                  f"<findings>{json.dumps(findings, ensure_ascii=False)}</findings>\n"
                  f"<conflicts>{conflicts}</conflicts>\n<changes_over_time>{changes}</changes_over_time>")
        if problems:
            prompt += f"\nYour previous report had these problems: {'; '.join(problems)}"
        report = run_agent(client, {**SUBAGENTS["synthesis"], "tools": []}, prompt, REPORT)
        print(f"[4] draft {attempt}: {len(report['established'])} established, {len(report['contested'])} contested")

        # Step 5: Check the report before anyone reads it. Did both sides of every conflict survive, is
        # neither of them stated as settled, and is every finding used? If not, say exactly what is missing and ask again.
        problems = report_problems(report, findings, conflicts)
        print("[5]   " + ("; ".join(problems) or "both sides kept, every finding used"))
        if not problems:
            break
    return {**report, "problems": problems}


def main(client) -> None:
    found = []
    for agent, prompt in (("web-search", "How much do street trees and pale pavement lower temperature in cities?"),
                          ("document-analysis", "How did heat-related ambulance calls change in Rivermouth? One finding per year.")):
        records = run_agent(client, SUBAGENTS[agent], prompt, FINDINGS)["findings"]
        print(f"[1] {agent}: {len(records)} findings, each with source, date and excerpt")
        found += records

    findings = {}
    for record in found:
        problem = problem_with(record)
        if problem:
            print(f"[2] dropped: {record['claim']}\n      {problem}")
        else:
            findings[f"F{len(findings) + 1}"] = record
    print(f"[2] kept {len(findings)} of {len(found)}")

    conflicts, changes = compare(findings)
    print(f"[3] conflicts: {conflicts}   changes over time: {changes}")
    report = write_report(client, findings, conflicts, changes)

    # Step 6: Code adds the source and date to every line by id. Claude never retypes a url, so a citation
    # can't be mistyped or lost on the way.
    def cite(fid: str) -> str:
        f = findings.get(fid)
        return f"({f['source_name']}, {f['published']}, {f['url']})" if f else f"({fid}: no such finding)"

    print("[6] ESTABLISHED")
    for item in report["established"]:
        print(f"    - {item['text']}\n      " + " ".join(dict.fromkeys(cite(i) for i in item["finding_ids"])))
    print("    CONTESTED")
    for item in report["contested"]:
        print(f"    - {item['topic']}")
        for position in item["positions"]:
            print(f"      * {position['text']}\n        {cite(position['finding_id'])}")
        print(f"      Why they differ: {item['why_they_differ']}")
    if report["problems"]:
        print(f"    NOT FIXED: {'; '.join(report['problems'])}")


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
SCRIPT = [
    reply("tool_use", tool_use("w1", "search_web", {"query": "street trees air temperature"}),
          tool_use("w2", "search_web", {"query": "pale pavement"})),
    reply("end_turn", text(json.dumps({"findings": WEB}))),
    reply("tool_use", tool_use("d1", "read_document", {"name": "rivermouth-heat-plan.pdf"})),
    reply("end_turn", text(json.dumps({"findings": DOCUMENT}))),
    # Draft 1 quietly picks the bigger number and leaves the other out. The check in step 5 catches it.
    reply("end_turn", text(json.dumps({"established": [{"text": "Street trees cool cities by 1.6 °C.", "finding_ids": ["F1"]}, CALLS],
                                       "contested": []}))),
    reply("end_turn", text(json.dumps({"established": [CALLS], "contested": [{
        "topic": "How much street trees cool the air",
        "positions": [{"finding_id": "F1", "text": "1.6 °C cooler in tree-lined streets at 14:00"},
                      {"finding_id": "F2", "text": "0.7 °C cooler on average across the city over 24 hours"}],
        "why_they_differ": "One measured single streets at the hottest time of day, the other a whole-city daily average."}]}))),
]

if __name__ == "__main__":
    try:
        main(get_client(SCRIPT))
    except AgentStopped as exc:
        print(f"[stopped early: {exc}]")
