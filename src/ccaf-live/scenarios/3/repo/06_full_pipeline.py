"""
S3.6 · The whole pipeline: fill the gaps, cite everything, survive a crash
Scenario 3 · Multi-Agent Research System

WHAT THE EXAM TESTS
  - After synthesis, look for gaps, send targeted follow-up tasks, and synthesise again, up to a set number of rounds.
  - Crash recovery: finished work is saved to files, and a manifest lists every task and its state. On restart the
    coordinator reads the manifest and carries on from there.
  - Every sentence in the report leads back to a source.

EXAM TRAP
  Starting the whole run again after a crash, or trusting a long conversation to be the record. Structured state in
  files is small and exact, and a new process can read it.

  The steps are fixed here, so the coordinator is this script and Claude does the planning, research and writing.
  In S3.1, S3.2 and S3.5 Claude is the coordinator. The records and their check come from S3.4.

RUN
  python 06_full_pipeline.py          scripted: run 1 loses its connection, run 2 finishes the job
  python 06_full_pipeline.py --live   real Claude. Stop it with Ctrl+C and run it again: it resumes.
                                      Its files are in research-run/; delete that folder to start over.
                                      (The scripted run uses research-run-demo/ and removes it.)
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
from pathlib import Path

from claude_env import LIVE, get_client, reply, text, tool_use
from team import QUESTION, SUBAGENTS, AgentStopped, json_format, obj, run_agent

claims = importlib.import_module("04_claims_and_conflicts")  # `import 04_...` is not valid Python
FOLDER = Path(__file__).resolve().parent / ("research-run" if LIVE else "research-run-demo")  # the demo never touches a live run's files
MANIFEST = FOLDER / "manifest.json"
MAX_FOLLOW_UPS = 2  # rounds of extra research, so the loop always ends

TEXT, IDS = {"type": "string"}, {"type": "array", "items": {"type": "string"}}
TASKS = {"type": "array", "items": obj(agent={"type": "string", "enum": ["web-search", "document-analysis"]}, prompt=TEXT)}
PLANNER = {"prompt": "You plan research. Split the question into 3-5 separate tasks that cover all of it: streets, homes, people, "
                     "cost. web-search finds studies; document-analysis reads rivermouth-heat-plan.pdf and eastvale-budget.pdf.",
           "tools": []}


def save(path: Path, data) -> None:
    """Write to a temporary file, then rename it: a crash can't leave half a file behind."""
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def add_tasks(manifest: dict, tasks: list[dict]) -> None:
    for task in tasks:
        manifest["tasks"].append({"id": f"T{len(manifest['tasks']) + 1}", **task, "status": "open"})
    save(MANIFEST, manifest)


def start(client) -> dict:
    # Step 1: Read the manifest if there is one; otherwise plan the work and write it down before doing
    # any of it. From here on the manifest, not a conversation, is the record of what is done.
    if MANIFEST.is_file():
        manifest = load(MANIFEST)
        states = ", ".join(f"{t['id']} {t['status']}" for t in manifest["tasks"])
        print(f"[1] manifest found: {states}")
        return manifest
    FOLDER.mkdir(exist_ok=True)
    manifest = {"question": QUESTION, "follow_ups": 0, "tasks": []}
    add_tasks(manifest, run_agent(client, PLANNER, QUESTION, json_format(tasks=TASKS))["tasks"])
    print(f"[1] no manifest: planned {len(manifest['tasks'])} tasks and saved them")
    return manifest


def do_open_tasks(client, manifest: dict) -> None:
    for task in manifest["tasks"]:
        if task["status"] != "open":
            continue
        # Step 2: Save the findings first, then mark the task done. In the other order, a crash in between
        # would leave a task marked done with nothing to show for it.
        try:
            found = run_agent(client, SUBAGENTS[task["agent"]], task["prompt"], claims.FINDINGS)["findings"]
            kept = [f for f in found if not claims.problem_with(f)]
            save(FOLDER / f"{task['id']}.json", kept)
            task["status"] = "done"
            print(f"[2] {task['id']} {task['agent']}: {len(kept)} finding(s) saved, {len(found) - len(kept)} dropped by the S3.4 check")
        except AgentStopped as exc:
            task["status"] = f"failed ({exc})"
            print(f"[2] {task['id']} {task['agent']}: {task['status']}")
        save(MANIFEST, manifest)


def all_findings(manifest: dict) -> dict[str, dict]:
    """Every saved finding with an id. Task order is fixed in the manifest, so the ids are the same after a restart."""
    saved = [f for t in manifest["tasks"] if t["status"] == "done" for f in load(FOLDER / f"{t['id']}.json")]
    return {f"F{n}": f for n, f in enumerate(saved, 1)}


def research_until_covered(client, manifest: dict) -> tuple[list, list]:
    while True:
        do_open_tasks(client, manifest)

        # Step 3: Synthesis draws conclusions from the saved findings and lists what they can't answer.
        prompt = (f"Question: {QUESTION}\n<findings>{json.dumps(all_findings(manifest), ensure_ascii=False)}</findings>\n"
                  "Give the conclusions with finding ids; keep both values when findings disagree. In gaps, list only tasks needed "
                  "to answer the question that no finding covers yet. Leave gaps empty if there are none.")
        failed = [t["prompt"] for t in manifest["tasks"] if t["status"].startswith("failed")]
        if failed:
            prompt += f"\nThese tasks failed. List each as a gap unless the findings cover it by now: {json.dumps(failed, ensure_ascii=False)}"
        result = run_agent(client, {**SUBAGENTS["synthesis"], "tools": []}, prompt,
                           json_format(points={"type": "array", "items": obj(text=TEXT, finding_ids=IDS)}, gaps=TASKS))
        print(f"[3] synthesis: {len(result['points'])} points, {len(result['gaps'])} gap(s)")
        if not result["gaps"] or manifest["follow_ups"] == MAX_FOLLOW_UPS:
            return result["points"], result["gaps"]

        # Step 4: Turn each gap into a new, narrow task and go round again. Only the gap is researched; the
        # finished tasks are not repeated. A gap still open after the last round is stated in the report.
        manifest["follow_ups"] += 1
        add_tasks(manifest, result["gaps"])
        print(f"[4]   follow-up {manifest['follow_ups']}: " + "; ".join(g["prompt"] for g in result["gaps"]))


def write_report(client, manifest: dict, points: list, gaps: list) -> None:
    # Step 5: The writer returns sentences with finding ids. It never types a url; code adds the sources.
    sentence = obj(text=TEXT, finding_ids=IDS)
    sections = {"type": "array", "items": obj(heading=TEXT, sentences={"type": "array", "items": sentence})}
    report = run_agent(client, SUBAGENTS["report-writer"], "Write the report. Give each sentence its finding ids.\n"
                       f"<points>{json.dumps(points, ensure_ascii=False)}</points>", json_format(title=TEXT, sections=sections))
    print(f"[5] report: {report['title']}")

    # Step 6: Check every citation while numbering the sources. A finding id that doesn't exist is marked in
    # the text, and so is a sentence with no source, instead of passing as fact.
    findings, sources, lines, unsourced = all_findings(manifest), [], [f"# {report['title']}"], 0
    unknown = []
    for section in report["sections"]:
        lines.append(f"\n## {section['heading']}")
        for item in section["sentences"]:
            urls = list(dict.fromkeys(findings[i]["url"] for i in item["finding_ids"] if i in findings))
            sources += [u for u in urls if u not in sources]
            bad = [i for i in item["finding_ids"] if i not in findings]
            unknown += bad
            unsourced += not urls
            marks = [f"[{sources.index(u) + 1}]" for u in urls] or ["[NO SOURCE]"]
            lines.append(f"{item['text']} " + "".join(marks + [f"[UNKNOWN: {i}]" for i in bad]))
    names = {f["url"]: f"{f['source_name']}, {f['published']}" for f in findings.values()}
    lines += ["\n## Sources"] + [f"[{n}] {names[u]}\n    {u}" for n, u in enumerate(sources, 1)]
    lines += ["\n## Not covered"] + [f"- {m}" for m in [g["prompt"] for g in gaps] or ["Nothing known to be missing."]]
    failed = [f"- {t['id']} {t['status']}: {t['prompt']}" for t in manifest["tasks"] if t["status"].startswith("failed")]
    lines += ["\n## Tasks that failed (a follow-up may have covered them)", *failed] if failed else []
    (FOLDER / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n[6] {len(sources)} sources, {unsourced} sentence(s) without one, {len(unknown)} unknown id(s)")


def run(client) -> None:
    manifest = start(client)
    points, gaps = research_until_covered(client, manifest)
    write_report(client, manifest, points, gaps)


def research(tool: str, tool_input: dict, *found: dict) -> list:
    return [reply("tool_use", tool_use("s1", tool, tool_input)), reply("end_turn", text(json.dumps({"findings": found})))]


def connection_lost(**_request):
    raise ConnectionError("connection lost (simulated)")


ROOFS = claims.record("Reflective roofs made top floors 2.1 °C cooler",
                      "Reflective paint on 240 roofs lowered top-floor indoor temperature by 2.1 °C in August 2024.", "Eastvale Housing Office",
                      "https://example.org/cool-roofs-eastvale", "2024-10-20", "roof_cooling_indoor_c", 2.1, 2024, "240 roofs, indoors")
CENTRES = claims.record("31% of residents over 70 knew their nearest cooling centre", "31% knew where their nearest cooling centre was",
                        "Rivermouth Health Watch", "https://example.com/cooling-centres-survey", "2025-08-05", "other", 31, 2025, "Survey of 900")
CENTRES["data_year"] = None  # the page doesn't say when the survey was done, so neither does the record
COSTS = claims.record("A tree costs $900 to plant, roof paint $14 per square metre",
                      "Roof painting cost $14 per square metre. A street tree cost $900 to plant and $45 a year to water.",
                      "City of Eastvale", "https://example.org/docs/eastvale-budget.pdf", "2025-01-15", "other", None, None, None)
POINTS = [
    {"text": "Trees cool streets: 1.6 °C at 14:00 in tree-lined streets, 0.7 °C as a daily city average.", "finding_ids": ["F1", "F2"]},
    {"text": "Reflective roofs cool top floors by 2.1 °C.", "finding_ids": ["F3"]},
    {"text": "Only 31% of residents over 70 knew their nearest cooling centre.", "finding_ids": ["F4"]}]
COST_POINT = {"text": "A street tree costs $900 to plant and $45 a year to water; roof paint costs $14 per square metre.", "finding_ids": ["F5"]}
COST_TASK = {"agent": "document-analysis", "prompt": "Read eastvale-budget.pdf: what do trees and roof paint cost?"}
RUN_1 = [
    reply("end_turn", text(json.dumps({"tasks": [
        {"agent": "web-search", "prompt": "How much do street trees cool the air?"},
        {"agent": "web-search", "prompt": "What do reflective roofs change indoors?"},
        {"agent": "web-search", "prompt": "Do older residents use cooling centres?"}]}))),
    *research("search_web", {"query": "street trees air temperature"}, *claims.WEB[:2]),
    connection_lost,
]
RUN_2 = [
    *research("search_web", {"query": "reflective roofs indoor temperature"}, ROOFS),
    *research("search_web", {"query": "cooling centres survey"}, CENTRES),
    reply("end_turn", text(json.dumps({"points": POINTS, "gaps": [COST_TASK]}))),
    *research("read_document", {"name": "eastvale-budget.pdf"}, COSTS),
    reply("end_turn", text(json.dumps({"points": [*POINTS, COST_POINT], "gaps": []}))),
    reply("end_turn", text(json.dumps({"title": "Cutting summer heat in cities", "sections": [
        {"heading": "What works", "sentences": POINTS[:2]},
        {"heading": "People and cost", "sentences": [POINTS[2], COST_POINT]}]}))),
]

if __name__ == "__main__":
    if LIVE:
        try:
            run(get_client([]))
        except AgentStopped as exc:
            print(f"[stopped early: {exc}] Finished tasks are saved; run it again to go on.")
    else:
        shutil.rmtree(FOLDER, ignore_errors=True)
        for number, script in enumerate((RUN_1, RUN_2), 1):
            print(f"--- run {number} ---")
            client = get_client(script)
            try:
                run(client)
            except ConnectionError as exc:
                print(f"    {exc}: the process ends here")
            print(f"    requests to Claude in run {number}: {len(client.requests)}")
        shutil.rmtree(FOLDER)  # the demo cleans up; a --live run keeps its files
