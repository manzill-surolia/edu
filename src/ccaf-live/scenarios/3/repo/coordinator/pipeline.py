"""
S3.6 · The whole pipeline: fill gaps, cite everything, survive a crash
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Crash recovery: finished work is saved to files, and a manifest
    lists every task and its state. On restart the coordinator reads it
    and carries on from there.
  - The coordinator checks the synthesis for gaps, sends targeted
    follow-up tasks, and starts synthesis again until coverage is
    sufficient.
  - Every sentence in the report leads back to a source.

KEY IDEAS
  - Structured state in files is small and exact, and a new process can
    read it.
  - Put a limit on the rounds. Some gaps never close: the report states
    them.
  - Distractor: "start the whole run again after a crash". Wrong: it
    pays a second time for work that was finished.
  - Distractor: "resume the long conversation, it holds everything".
    Wrong: it may be gone or too long, and old tool results in it may be
    out of date.
  - Distractor: "run the whole pipeline again when a topic is missing".
    Wrong: only the gap needs work. One targeted task, then synthesis
    again, is enough.

RUN
  python -m coordinator.pipeline          run 1 loses its connection,
                                          run 2 finishes (scripted)
  python -m coordinator.pipeline --live   real Claude; Ctrl+C stops it
  The live run keeps its files in research-run/. Run it again and it
  resumes; delete that folder to start over.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

from coordinator.brief import AREAS, QUESTION
from provenance.claims import cite, collect, with_ids
from provenance.conflicts import MAX_DRAFTS, compare, one_sided
from sources import library
from state.manifest import Manifest
from subagents.report_writer import with_sources, write_report
from subagents.runner import AgentStopped, Subagent, quiet, run_subagent
from subagents.synthesis import SYNTHESIS
from subagents.team import TEAM
from tools.errors import SearchLog
from tools.schema import IDS, TEXT, json_format, obj
from tools.scoped import with_log

PROJECT = Path(__file__).resolve().parents[1]
MAX_FOLLOW_UPS = 2  # rounds of extra research, so the loop always ends

# The steps are fixed here, so the coordinator is this script, and Claude does the planning, research and writing.
# In S3.1, S3.2 and S3.5 Claude is the coordinator. S3.2 checks the plan before the work starts; this page checks
# the findings afterwards, which also catches what looked covered in the plan. A real system can do both.
TASKS = {"type": "array", "items": obj(
    agent={"type": "string", "enum": ["web-search", "document-analysis"]}, prompt=TEXT)}
PLAN = json_format(tasks=TASKS)
CONCLUSIONS_AND_GAPS = json_format(points={"type": "array", "items": obj(text=TEXT, finding_ids=IDS)}, gaps=TASKS)
PLANNER = Subagent(
    name="planner", description="The coordinator's own planning step", tools=[],
    prompt="You plan research. Split the question into 3-5 separate tasks that cover all of it: "
           f"{', '.join(AREAS.values())}. web-search finds studies; document-analysis reads "
           f"{' and '.join(library.document_names())}.")


def start(client, manifest: Manifest, log=quiet) -> None:
    # Step 1: Read the manifest if there is one; otherwise plan the work and write it down before doing
    # any of it. From here on the manifest, not a conversation, is the record of what is done.
    if manifest.found:
        if manifest.data["question"] != QUESTION:
            raise SystemExit(f"{manifest.folder.name}/ holds a run for another question. Delete it to start this one.")
        log("[1] manifest found: " + ", ".join(f"{t['id']} {t['status']}" for t in manifest.tasks))
        return
    manifest.data["question"] = QUESTION
    manifest.add(run_subagent(client, PLANNER, QUESTION, PLAN)["tasks"])
    log(f"[1] no manifest: planned {len(manifest.tasks)} tasks and saved them")


def do_open_tasks(client, manifest: Manifest, log=quiet) -> None:
    for task in manifest.open_tasks():
        searches = SearchLog()  # S3.5: a search without an answer must not end up as "nothing found"
        try:
            kept, dropped = collect(client, TEAM[task["agent"]], task["prompt"], toolbox=with_log(searches))
            why_failed = "timeout" if searches.failures and not kept else ""
        except AgentStopped as exc:
            why_failed = str(exc)
        if why_failed:
            manifest.fail(task, why_failed)
            log(f"[2] {task['id']} {task['agent']}: {task['status']}")
            continue

        if searches.failures:
            task["not_reached"] = [f["attempted_query"] for f in searches.failures]
        manifest.finish(task, kept)
        log(f"[2] {task['id']} {task['agent']}: {len(kept)} finding(s) saved, {dropped} dropped by the source check")


def conclude(client, findings: dict, no_answer: list[str], log=quiet) -> dict:
    """Points with finding ids, plus the gaps. Points that hide one side of a conflict go back, as in S3.4."""
    # Step 3: Synthesis draws conclusions from the saved findings and lists what they can't answer.
    conflicts = compare(findings)[0]
    prompt = (f"Question: {QUESTION}\n<findings>{json.dumps(findings, ensure_ascii=False)}</findings>\n"
              f"<conflicts>{conflicts}</conflicts>\n"
              "Code has already checked each excerpt against its source. Give the conclusions with finding ids; "
              "keep both values in one point when findings disagree. In gaps, list only tasks needed to answer the "
              "question that no finding covers yet. Leave gaps empty if there are none.")
    if no_answer:
        prompt += ("\nThese tasks and searches got no answer, which does not mean there is nothing to find. List each "
                   f"as a gap unless the findings cover it by now: {json.dumps(no_answer, ensure_ascii=False)}")
    sent_back = ""
    for _ in range(MAX_DRAFTS):
        result = run_subagent(client, SYNTHESIS, prompt + sent_back, CONCLUSIONS_AND_GAPS)
        log(f"[3] synthesis: {len(result['points'])} points, {len(result['gaps'])} gap(s)")
        problems = one_sided(result["points"], conflicts)
        if not problems:
            break
        log(f"[3]   sent back: {'; '.join(problems)}")
        sent_back = f"\nYour previous conclusions had these problems: {'; '.join(problems)}"
    return result


def research_until_covered(client, manifest: Manifest, log=quiet) -> tuple[list, list]:
    """Conclusions with finding ids, and the gaps that are still open after the last round."""
    while True:
        do_open_tasks(client, manifest, log)
        no_answer = [t["prompt"] for t in manifest.failed_tasks()] + manifest.not_reached()
        result = conclude(client, with_ids(manifest.findings()), no_answer, log)
        if not result["gaps"] or manifest.data["follow_ups"] == MAX_FOLLOW_UPS:
            return result["points"], result["gaps"]

        # Step 4: Turn each gap into a new, narrow task and go round again. Only the gap is researched; the
        # finished tasks are not repeated. A gap still open after the last round is stated in the report.
        manifest.data["follow_ups"] += 1
        manifest.add(result["gaps"])
        log(f"[4]   follow-up {manifest.data['follow_ups']}: " + "; ".join(g["prompt"] for g in result["gaps"]))


def left_out(report: dict, findings: dict) -> list[str]:
    """Findings that contradict another one and that the writer dropped: the reader must still see them."""
    used = {i for section in report["sections"] for s in section["sentences"] for i in s["finding_ids"]}
    disputed = dict.fromkeys(i for pair in compare(findings)[0] for i in pair)
    return [f"{findings[i]['claim']} {cite(i, findings)}" for i in disputed if i not in used]


def publish(client, manifest: Manifest, points: list, gaps: list, log=quiet) -> str:
    report = write_report(client, points)
    log(f"[5] report: {report['title']}")
    findings = with_ids(manifest.findings())
    lines, citations = with_sources(report, findings)
    if hidden := left_out(report, findings):
        lines += ["\n## Sources disagree, and the text above leaves this out", *(f"- {finding}" for finding in hidden)]

    no_answer = [f"- {t['id']} {t['status']}: {t['prompt']}" for t in manifest.failed_tasks()]
    no_answer += [f"- NOT REACHED, the search did not answer: {query}" for query in manifest.not_reached()]
    if gaps or not no_answer:
        lines += ["\n## Not covered"] + ([f"- {gap['prompt']}" for gap in gaps] or ["- Nothing known to be missing."])
    if no_answer:
        lines += ["\n## No answer (a follow-up may have covered it)", *no_answer]
    text = "\n".join(lines) + "\n"
    (manifest.folder / "report.md").write_text(text, encoding="utf-8")
    log(textwrap.indent(text, "  "))  # on the screen, a line that starts with # is a note from explain.py
    log(f"[6] {citations}")
    return text


def run(client, folder: Path, log=quiet) -> str:
    """One complete run, or the rest of one that was cut off. Returns the report."""
    manifest = Manifest(folder)
    start(client, manifest, log)
    points, gaps = research_until_covered(client, manifest, log)
    return publish(client, manifest, points, gaps, log)


def main() -> None:
    from claude_env import LIVE, get_client
    from explain import explained

    say = explained({
        1: "The plan goes into a file, the manifest, before any work starts. After a crash, the next run reads it and goes on.",
        2: "First save the findings, then mark the task done. So a crash can't leave a task marked done with nothing behind it.",
        3: "Synthesis draws conclusions from the saved findings and says which parts of the question they can't answer.",
        4: "Each gap becomes a new, narrow task. Finished tasks aren't repeated, and the number of rounds is limited.",
        5: "The writer gives every sentence the ids of its findings. It never types a url: code adds the sources.",
        6: "While numbering the sources, code checks every id. A wrong id or a missing source is marked, so it can't pass as fact.",
    })
    if LIVE:
        import anthropic

        try:
            run(get_client([]), PROJECT / "research-run", log=say)
        except (AgentStopped, anthropic.APIError, KeyboardInterrupt) as exc:
            print(f"[stopped early: {str(exc) or 'Ctrl+C'}] Finished tasks are saved; run it again to go on.")
        return

    import shutil

    from demo import lost_connection

    folder = PROJECT / "research-run-demo"  # never the folder of a live run
    shutil.rmtree(folder, ignore_errors=True)
    for number, script in enumerate((lost_connection.RUN_1, lost_connection.RUN_2), 1):
        print(f"--- run {number} ---")
        client = get_client(script)
        try:
            run(client, folder, log=say)
        except ConnectionError as exc:
            print(f"    {exc}: the process ends here")
        print(f"    requests to Claude in run {number}: {len(client.requests)}")
    shutil.rmtree(folder)


if __name__ == "__main__":
    main()
