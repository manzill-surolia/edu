"""
The whole pipeline: fill gaps, cite everything, survive a crash.

Plan, research, follow-up rounds, report, restart.
  - The manifest in state/ records what is done.
  - Gaps become new tasks; every sentence of the report is cited.

Run:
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

# The steps are fixed here, so the coordinator is this script.
# Claude does the planning, the research and the writing.
# In coordinator/loop.py, decompose.py and recovery.py Claude coordinates.
# decompose.py checks the plan before the work starts; this file checks
# the findings afterwards, which also catches what only looked covered.
# A real system can do both.
TASKS = {"type": "array", "items": obj(
    agent={"type": "string", "enum": ["web-search", "document-analysis"]}, prompt=TEXT)}
PLAN = json_format(tasks=TASKS)
CONCLUSIONS_AND_GAPS = json_format(points={"type": "array", "items": obj(text=TEXT, finding_ids=IDS)}, gaps=TASKS)
PLANNER = Subagent(
    name="planner", description="The coordinator's own planning step", tools=[],
    prompt="You plan research. Split the question into 3-5 separate tasks that cover all of it: "
           f"{', '.join(AREAS.values())}. web-search finds studies; document-analysis reads "
           f"{' and '.join(library.document_names())}.")


#   Good practice: save the plan and each task's status to a file before any work starts, and read that file first on every run, so a crash resumes instead of starting over.

#   Bad practice: keeping the plan only in the model's conversation: a crash loses it, and the next run plans from nothing and pays again for work already done.

# We define start(): it goes on from the saved plan in the manifest, or makes a new plan and saves it before any work starts (-> None).
def start(client, manifest: Manifest, log=quiet) -> None:
    # Step 1:

    # If manifest.found, an earlier run left its manifest.json, so we go on from it.
    if manifest.found:
        # If the saved question isn't QUESTION, we raise SystemExit, which ends the program, rather than mix the two runs.
        if manifest.data["question"] != QUESTION:
            raise SystemExit(f"{manifest.folder.name}/ holds a run for another question. Delete it to start this one.")

        # We log every task's id and status, joined with ", ".
        log("[1] manifest found: " + ", ".join(f"{t['id']} {t['status']}" for t in manifest.tasks))

        # We return: the saved plan stands, and nothing is planned again.
        return

    # With no manifest, we write QUESTION into manifest.data.
    manifest.data["question"] = QUESTION

    # run_subagent(client, PLANNER, QUESTION, PLAN) has the planner split QUESTION into tasks in the PLAN format; manifest.add() saves its "tasks" as open before any work starts.
    manifest.add(run_subagent(client, PLANNER, QUESTION, PLAN)["tasks"])

    # We log how many tasks were planned and saved.
    log(f"[1] no manifest: planned {len(manifest.tasks)} tasks and saved them")


def do_open_tasks(client, manifest: Manifest, log=quiet) -> None:
    for task in manifest.open_tasks():
        searches = SearchLog()  # a search without an answer must not end up as "nothing found"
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


#   Good practice: ask the synthesis agent to list, in a field of their own, the parts of the question no finding answers, so gaps are named instead of filled with guesses.

#   Bad practice: asking only for conclusions: the model may cover a part with no evidence, such as the cost, with a plausible guess, and the report reads as complete.

# We define conclude(): it returns synthesis's points with finding ids, plus the gaps; points that hide one side of a conflict go back (provenance/conflicts.py) (-> dict).
def conclude(client, findings: dict, no_answer: list[str], log=quiet) -> dict:
    # Step 3:

    # compare(findings) returns the conflicts and the changes over time; [0] keeps the conflicts.
    conflicts = compare(findings)[0]

    # An f-string builds the prompt: every saved finding in full, with its id (json.dumps writes them as JSON), the conflicts, and it asks for gaps only where no finding covers the question.
    prompt = (f"Question: {QUESTION}\n<findings>{json.dumps(findings, ensure_ascii=False)}</findings>\n"
              f"<conflicts>{conflicts}</conflicts>\n"
              "Code has already checked each excerpt against its source. Give the conclusions with finding ids; "
              "keep both values in one point when findings disagree. In gaps, list only tasks needed to answer the "
              "question that no finding covers yet. Leave gaps empty if there are none.")

    # If no_answer is not empty, we add (`+=`) those tasks and searches to the prompt, so synthesis lists them as gaps, not as "nothing to find".
    if no_answer:
        prompt += ("\nThese tasks and searches got no answer, which does not mean there is nothing to find. List each "
                   f"as a gap unless the findings cover it by now: {json.dumps(no_answer, ensure_ascii=False)}")

    # We start sent_back empty: there are no problems to send back yet.
    sent_back = ""

    # We ask for up to MAX_DRAFTS drafts (`_` because the draft number isn't used).
    for _ in range(MAX_DRAFTS):
        # run_subagent(client, SYNTHESIS, prompt + sent_back, CONCLUSIONS_AND_GAPS) asks synthesis for points and gaps in that JSON format.
        result = run_subagent(client, SYNTHESIS, prompt + sent_back, CONCLUSIONS_AND_GAPS)

        # We log how many points and gaps it gave.
        log(f"[3] synthesis: {len(result['points'])} points, {len(result['gaps'])} gap(s)")

        # one_sided(points, conflicts) lists the conflicts that no single point shows with both of its findings.
        problems = one_sided(result["points"], conflicts)

        # If there is no problem, break ends the loop and this draft stands.
        if not problems:
            break

        # We log the problems that go back.
        log(f"[3]   sent back: {'; '.join(problems)}")

        # We set sent_back to a line that names the problems; the next round adds it to the end of the prompt.
        sent_back = f"\nYour previous conclusions had these problems: {'; '.join(problems)}"

    # We return the last draft, with its points and gaps.
    return result


# We define research_until_covered(): it researches in rounds and returns the conclusions with finding ids and the gaps still open after the last round (-> tuple[list, list]).
def research_until_covered(client, manifest: Manifest, log=quiet) -> tuple[list, list]:
    # while True repeats the rounds until the return below ends them.
    while True:
        # do_open_tasks(client, manifest, log) runs only the tasks that are still open.
        do_open_tasks(client, manifest, log)

        # no_answer holds the prompts of the failed tasks, plus the searches that were never answered (manifest.not_reached()).
        no_answer = [t["prompt"] for t in manifest.failed_tasks()] + manifest.not_reached()

        # We call conclude() with every saved finding, numbered F1, F2 ... by with_ids(), and the list of what got no answer; result holds its points and gaps.
        result = conclude(client, with_ids(manifest.findings()), no_answer, log)

        # If no gap is left, or (`or`) MAX_FOLLOW_UPS rounds are already done, we return the points and the gaps.
        if not result["gaps"] or manifest.data["follow_ups"] == MAX_FOLLOW_UPS:
            return result["points"], result["gaps"]

        #   Good practice: turn each gap into a new, narrow task, run only the tasks still open, and cap the follow-up rounds so the research loop always ends.

        #   Bad practice: re-running the whole research for one gap repeats finished tasks and pays twice; with no cap on rounds, the loop may never stop.

        # Step 4:

        # We count one more follow-up round in the manifest.
        manifest.data["follow_ups"] += 1

        # manifest.add(result["gaps"]) saves each gap as an open task, and do_open_tasks() in the next round runs only open tasks.
        manifest.add(result["gaps"])

        # We log the follow-up round and, joined with "; ", the prompt of each new task.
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
