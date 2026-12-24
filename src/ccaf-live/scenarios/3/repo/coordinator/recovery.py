"""
What the coordinator does with a failure.

  - It reads the failure and tries another source.
  - Code lists what stays open, in the coverage notes.
"""

from __future__ import annotations

import json

from coordinator.agent_tool import agent_tool, tool_result
from coordinator.loop import Answer, run_coordinator
from subagents.runner import AgentStopped, quiet, run_subagent
from subagents.team import TEAM
from tools.errors import SearchLog
from tools.scoped import with_log

SYSTEM = ("You coordinate a research team. Delegate with the Agent tool. Each result lists findings, empty_searches "
          "(searched, nothing found) and failures (never answered). For a failure, try one of its alternatives once. "
          "If a topic stays open, answer with what you have and say what is missing.")


def report_up(client, call, log=quiet) -> dict:
    """Run one subagent. Whatever happens, the coordinator gets a report with the same fields."""
    searches = SearchLog(log)
    who = TEAM[call.input["subagent_type"]]
    try:
        answer = run_subagent(client, who, call.input["prompt"], toolbox=with_log(searches))
    except AgentStopped as exc:
        answer = ""
        searches.failures.append({"failure_type": f"subagent stopped: {exc}", "attempts": 1,
                                  "attempted_query": call.input["description"]})

    # Step 4: Send up partial results with the failures, neither silently suppressing errors nor terminating entire workflows.
    #
    #   The web-search subagent found the cooling-centre survey and searched for drinking fountains in vain, but the search for heat deaths by age never got an answer: hiding that would make the work look complete, and stopping everything would throw the survey away.
    #
    #   Good practice: send a subagent's partial results up together with what failed, in the same fields every time, so the coordinator sees what is done and what is still open.
    #   Bad practice: catching a failed search and saying nothing, or letting it stop the whole run: the first makes a gap look like finished work, the second loses what was already found.
    #
    #   So every report has the same fields whatever happened, a status, the findings, the empty searches and the failures: report_up(client, call, log) builds it from the SearchLog.
    # A subagent has answered searches when it found pages or found nothing; both are answers.
    answered = searches.found or searches.empty
    # complete has no failures; partial has some, but an answer and an answered search too; anything else has failed.
    status = "complete" if not searches.failures else "partial" if answer and answered else "failed"
    log(f"[4] {who.name} reports: {status}, {len(searches.empty)} empty, {len(searches.failures)} failed")
    # The findings go up together with empty_searches and failures, so the coordinator sees all three.
    return {"status": status, "findings": answer, "empty_searches": searches.empty, "failures": searches.failures}


class Recovery:
    """The coordinator's side: hands each report to Claude, and keeps them all for the coverage notes."""

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.reports: list[dict] = []

    def run_calls(self, calls: list) -> list[dict]:
        # Worked out once per reply: what the coordinator knew when it wrote these calls.
        after_failure = any(r["failures"] for r in self.reports)
        why = "[5] after the failure, coordinator tries" if after_failure else "coordinator starts"
        results = []
        for call in calls:
            # Step 5: Let the coordinator make appropriate decisions: it picks the next move from the failure it has read.
            #
            #   The failure says the search for heat deaths by age never answered and that document-analysis can read the heat plan; with that, the coordinator can make one of the intelligent coordinator recovery decisions, and asks for the ambulance calls in the plan instead of running the same search again.
            #
            #   Good practice: return the whole failure report to the coordinator as the tool result, with what was tried and the alternatives, so Claude can choose a different source.
            #   Bad practice: passing back only "failed": Claude has nothing to choose from, so it may run the same search again or drop the topic.
            #
            #   So each Agent call runs through report_up(client, call, log), and the whole report goes back to Claude as the call's result: Recovery.run_calls(calls) does it.
            # After a failure the log marks the coordinator's next calls, so the recovery shows.
            self.log(f"{why}: {call.input['subagent_type']}, {call.input['description']}")
            # report_up(self.client, call, self.log) runs the subagent; every report is also kept in self.reports for the coverage notes.
            report = report_up(self.client, call, self.log)
            self.reports.append(report)
            # Only a failed report is marked as an error; a partial one is a normal result, with its findings and failures as JSON.
            failed = report["status"] == "failed"
            results.append(tool_result(call, json.dumps(report, ensure_ascii=False), failed))
        return results

    def coverage_notes(self) -> list[str]:
        # Step 6: Write coverage annotations in code: which topic areas have gaps due to unavailable sources.
        #
        #   The answer in the scripted run says that deaths by age could not be checked, but only because Claude chose to; another run might leave it out, and no reader could tell "nothing was found" from "the source never answered".
        #
        #   Good practice: write the coverage notes in code from what was recorded, not from Claude's answer, because whether Claude mentions a gap can change from one run to the next.
        #   Bad practice: counting on Claude's final answer to admit what it couldn't check: one run says so, the next may not, and the report then hides the gap.
        #
        #   So code writes the notes from the recorded reports, "searched, nothing found" for each empty search and NOT REACHED for each failure: coverage_notes() lists them under the report.
        # Each empty search of every report becomes a "searched, nothing found" note: a result, not a gap.
        notes = [f"searched, nothing found: {query}" for r in self.reports for query in r["empty_searches"]]
        # Each failure becomes a NOT REACHED note with its failure_type and attempts: a question that stays open.
        for r in self.reports:
            # r["failures"] holds one record per search that failed, with the query it tried.
            for f in r["failures"]:
                notes.append(f"NOT REACHED ({f['failure_type']}, {f['attempts']} attempts): {f['attempted_query']}")
        # With no report at all, the one note says that nothing was researched.
        return notes if self.reports else ["NOTHING RESEARCHED: the coordinator started no subagent"]


def research(client, request: str, log=quiet) -> tuple[Answer, list[str]]:
    """Answer the request. Also returns the coverage notes that belong under the report."""
    log(f"user: {request}")
    recovery = Recovery(client, log)
    answer = run_coordinator(client, request, system=SYSTEM, tool=agent_tool("web-search", "document-analysis"),
                             run_calls=recovery.run_calls)
    notes = recovery.coverage_notes()
    log(f"report: {answer.text}")
    log("[6] coverage notes")
    for note in notes:
        log(f"    {note}")
    return answer, notes
