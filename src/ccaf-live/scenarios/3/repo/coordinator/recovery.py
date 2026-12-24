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

    # Step 4: Send up the partial results together with the failures.
    #   Why: a failed search doesn't throw away what the others found.
    #   - status says at a glance whether the work is complete.
    #   - "partial" needs at least one answered search: a subagent that only
    #     says "no answer" has failed.
    answered = searches.found or searches.empty
    status = "complete" if not searches.failures else "partial" if answer and answered else "failed"
    log(f"[4] {who.name} reports: {status}, {len(searches.empty)} empty, {len(searches.failures)} failed")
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
            # Step 5: Let the coordinator pick the next move from the failure.
            #   Why: it has read the failure and its alternatives.
            #   - Here it asks another subagent for a related number
            #     instead of repeating the same search.
            self.log(f"{why}: {call.input['subagent_type']}, {call.input['description']}")
            report = report_up(self.client, call, self.log)
            self.reports.append(report)
            failed = report["status"] == "failed"
            results.append(tool_result(call, json.dumps(report, ensure_ascii=False), failed))
        return results

    def coverage_notes(self) -> list[str]:
        # Step 6: Write the coverage notes in code, from the recorded reports.
        #   Why: a smooth answer can't hide a gap.
        #   - "Nothing found" is a result; "not reached" is an open question.
        notes = [f"searched, nothing found: {query}" for r in self.reports for query in r["empty_searches"]]
        notes += [f"NOT REACHED ({f['failure_type']}, {f['attempts']} attempts): {f['attempted_query']}"
                  for r in self.reports for f in r["failures"]]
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
