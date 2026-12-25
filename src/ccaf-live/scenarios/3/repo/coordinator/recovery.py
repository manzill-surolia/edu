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


# report_up(): runs one subagent and, whatever happens, gives the coordinator a report with the same fields.
#   def report_up(...)  makes a function with this name; run_calls()
#                       of Recovery below and the tests call it
#   client              the connection to the model
#   call                input: one Agent call, subagent_type "web-search"
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> dict             returns the report: {"status": "partial",
#                       "findings": ..., "empty_searches": [...],
#                       "failures": [...]}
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
        #   "failure_type": f"..."  "subagent stopped: ..." and the reason
        #   "attempts": 1           it was tried once
        #   "attempted_query": ...  the call's description
        searches.failures.append({"failure_type": f"subagent stopped: {exc}", "attempts": 1,
                                  "attempted_query": call.input["description"]})

    #   Good practice: send a subagent's partial results up together with what failed, in the same fields every time, so the coordinator sees what is done and what is still open.

    #   Bad practice: catching a failed search and saying nothing, or letting it stop the whole run: the first makes a gap look like finished work, the second loses what was already found.

    # Step 4:

    # answered is not empty when some search got an answer.
    #   searches.found  the searches that found something
    #   ... or ...      searches.found, or searches.empty when it is empty
    answered = searches.found or searches.empty

    # If no search failed, status is "complete".
    if not searches.failures:
        status = "complete"
    elif answer and answered:
        # If some failed but there is an answer and an answered search too, status is "partial": what was found still counts.
        status = "partial"
    else:
        # Otherwise status is "failed": nothing came back that the coordinator can use.
        status = "failed"

    # We log the subagent's name, its status and how many searches came back empty or failed: "[4] web-search reports: partial, 1 empty, 1 failed".
    log(f"[4] {who.name} reports: {status}, {len(searches.empty)} empty, {len(searches.failures)} failed")

    # We return the findings together with empty_searches and failures, so the coordinator sees all three.
    return {"status": status, "findings": answer, "empty_searches": searches.empty, "failures": searches.failures}


class Recovery:
    """The coordinator's side: hands each report to Claude, and keeps them all for the coverage notes."""

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.reports: list[dict] = []

    # run_calls(): runs every Agent call of one reply with report_up() and gives back one tool result for each.
    #   def run_calls(...)  makes a function with this name; the
    #                       coordinator's loop calls it once per reply
    #   self                the Recovery object, with the reports so far
    #   calls: list         input: the Agent calls of one reply, 1 here
    #   -> list[dict]       returns one tool_result for each call
    def run_calls(self, calls: list) -> list[dict]:
        # Once per reply, any() checks whether an earlier report had failures, which is what the coordinator knew when it wrote these calls.
        #   r["failures"] for r in ...  a short loop: each one's failures
        #   any(...)                    True when one of them is not empty
        after_failure = any(r["failures"] for r in self.reports)

        # If an earlier report had failures, the log line starts with "[5] after the failure, coordinator tries".
        if after_failure:
            why = "[5] after the failure, coordinator tries"
        else:
            # If not, the log line starts with "coordinator starts".
            why = "coordinator starts"

        # We start an empty list, results, for one tool result per call.
        results = []

        # We go through the calls one by one.
        for call in calls:
            #   Good practice: return the whole failure report to the coordinator as the tool result, with what was tried and the alternatives, so the model can choose a different source.

            #   Bad practice: passing back only "failed": the model has nothing to choose from, so it may run the same search again or drop the topic.

            # Step 5:

            # We log the call's subagent_type and description after why: "coordinator starts: web-search, Protecting older residents".
            self.log(f"{why}: {call.input['subagent_type']}, {call.input['description']}")

            # report_up(self.client, call, self.log) runs the subagent and returns its report.
            report = report_up(self.client, call, self.log)

            # We append every report to self.reports too, for the coverage notes.
            self.reports.append(report)

            # failed is True only for a failed report, so only it is marked as an error; a partial one is a normal result.
            failed = report["status"] == "failed"

            # json.dumps() writes the whole report as JSON text, with its findings and failures (ensure_ascii=False keeps "°C" as it is).
            report_as_json = json.dumps(report, ensure_ascii=False)

            # We append tool_result(call, report_as_json, failed): the report for this call, marked is_error only if failed.
            results.append(tool_result(call, report_as_json, failed))

        # We return the results, one for each call.
        return results

    #   Good practice: write the coverage notes in code from what was recorded, not from the model's answer, because whether the model mentions a gap can change from one run to the next.

    #   Bad practice: counting on the model's final answer to admit what it couldn't check: one run says so, the next may not, and the report then hides the gap.

    # coverage_notes(): writes in code the notes that go under the report, from the reports kept in self.reports.
    #   def coverage_notes(...)  makes a function with this name; research()
    #                            below calls it
    #   self                     the Recovery object, with every report
    #   -> list[str]             returns the notes: ["searched, nothing
    #                            found: drinking fountains", ...]
    def coverage_notes(self) -> list[str]:
        # Step 6:

        # We start an empty list, notes, for the notes under the report.
        notes = []

        # We go through the reports one by one, in the order the subagents ran.
        for r in self.reports:
            # Each of r["empty_searches"], the searches that were answered but found nothing, becomes a note: "searched, nothing found: drinking fountains".
            for query in r["empty_searches"]:
                notes.append(f"searched, nothing found: {query}")

        # We go through the reports one by one.
        for r in self.reports:
            # We go through r["failures"], one record per failed search, and append for each a NOT REACHED note with its failure_type, attempts and query: a question that stays open.
            for f in r["failures"]:
                notes.append(f"NOT REACHED ({f['failure_type']}, {f['attempts']} attempts): {f['attempted_query']}")

        # If there is at least one report, we return the notes.
        if self.reports:
            return notes

        # With no report at all, an empty list would read as "no gaps", so we return one note that says nothing was researched.
        return ["NOTHING RESEARCHED: the coordinator started no subagent"]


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
