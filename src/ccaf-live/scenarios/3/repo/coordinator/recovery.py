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


# We define report_up(): it runs one subagent and, whatever happens, gives the coordinator a report with the same fields (-> dict).
def report_up(client, call, log=quiet) -> dict:
    # We make searches, a SearchLog(log): this subagent's search tool, which records what was found, what came back empty and what failed.
    searches = SearchLog(log)

    # We look up the subagent in TEAM by the call's subagent_type.
    who = TEAM[call.input["subagent_type"]]

    # We run the subagent inside try, so the except below can catch AgentStopped when it stops early.
    try:
        # run_subagent() runs it on the coordinator's prompt, with with_log(searches) as its toolbox, so every search is recorded.
        answer = run_subagent(client, who, call.input["prompt"], toolbox=with_log(searches))
    except AgentStopped as exc:
        # A subagent that stopped early has no answer, so we set answer to an empty text.
        answer = ""

        # We append the stop to searches.failures as one more failure, with the call's description as the query it tried.
        searches.failures.append({"failure_type": f"subagent stopped: {exc}", "attempts": 1,
                                  "attempted_query": call.input["description"]})

    #   Good practice: send a subagent's partial results up together with what failed, in the same fields every time, so the coordinator sees what is done and what is still open.

    #   Bad practice: catching a failed search and saying nothing, or letting it stop the whole run: the first makes a gap look like finished work, the second loses what was already found.

    # Step 4:

    # answered is not empty when some search got an answer (`or` takes searches.found, or searches.empty when searches.found is empty).
    answered = searches.found or searches.empty

    # We set status: "complete" with no failures; "partial" with some, but an answer and an answered search too; otherwise "failed" (two `if … else` in a row).
    status = "complete" if not searches.failures else "partial" if answer and answered else "failed"

    # We log the subagent's name, its status and how many searches came back empty or failed.
    log(f"[4] {who.name} reports: {status}, {len(searches.empty)} empty, {len(searches.failures)} failed")

    # We return the findings together with empty_searches and failures, so the coordinator sees all three.
    return {"status": status, "findings": answer, "empty_searches": searches.empty, "failures": searches.failures}


class Recovery:
    """The coordinator's side: hands each report to Claude, and keeps them all for the coverage notes."""

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.reports: list[dict] = []

    # We define run_calls(): it runs every Agent call of one reply with report_up() and returns one tool result for each (-> list[dict]).
    def run_calls(self, calls: list) -> list[dict]:
        # Once per reply, any() checks whether an earlier report had failures, which is what the coordinator knew when it wrote these calls.
        after_failure = any(r["failures"] for r in self.reports)

        # We pick the start of the log line: "after the failure, coordinator tries" or "coordinator starts" (`if … else` picks one).
        why = "[5] after the failure, coordinator tries" if after_failure else "coordinator starts"

        # We start an empty list, results, for one tool result per call.
        results = []

        # We go through the calls one by one.
        for call in calls:
            #   Good practice: return the whole failure report to the coordinator as the tool result, with what was tried and the alternatives, so the model can choose a different source.

            #   Bad practice: passing back only "failed": the model has nothing to choose from, so it may run the same search again or drop the topic.

            # Step 5:

            # We log the call's subagent_type and description after why.
            self.log(f"{why}: {call.input['subagent_type']}, {call.input['description']}")

            # report_up(self.client, call, self.log) runs the subagent and returns its report.
            report = report_up(self.client, call, self.log)

            # We append every report to self.reports too, for the coverage notes.
            self.reports.append(report)

            # failed is True only for a failed report, so only it is marked as an error; a partial one is a normal result.
            failed = report["status"] == "failed"

            # We append tool_result(call, ...): the whole report as JSON (json.dumps), with its findings and failures, marked is_error only if failed.
            results.append(tool_result(call, json.dumps(report, ensure_ascii=False), failed))

        # We return the results, one for each call.
        return results

    #   Good practice: write the coverage notes in code from what was recorded, not from the model's answer, because whether the model mentions a gap can change from one run to the next.

    #   Bad practice: counting on the model's final answer to admit what it couldn't check: one run says so, the next may not, and the report then hides the gap.

    # We define coverage_notes(): it writes in code the notes that go under the report, from the reports kept in self.reports (-> list[str]).
    def coverage_notes(self) -> list[str]:
        # Step 6:

        # Every empty search of every report becomes a "searched, nothing found" note (the brackets are a short double for loop).
        notes = [f"searched, nothing found: {query}" for r in self.reports for query in r["empty_searches"]]

        # We go through the reports one by one.
        for r in self.reports:
            # We go through r["failures"], one record per failed search, and append for each a NOT REACHED note with its failure_type, attempts and query: a question that stays open.
            for f in r["failures"]:
                notes.append(f"NOT REACHED ({f['failure_type']}, {f['attempts']} attempts): {f['attempted_query']}")

        # We return the notes; with no report at all, the one note says that nothing was researched (`if … else`).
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
