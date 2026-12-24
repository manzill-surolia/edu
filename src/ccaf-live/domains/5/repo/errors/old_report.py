"""The report as it was: two words for every error, none in the report.

It runs with scripted replies only.
  - The subagents, their prompts and the sources are the same as today.
  - What differs is what the code does with an error: it repeats the
    call whatever was wrong, says "search failed", and passes an
    empty list on.
"""

from __future__ import annotations

import json

from agent.answers import ask
from agent.loop import run_agent
from errors.error_form import READERS
from errors.subagents import TEAM
from tools.bank_tools import fail, ok, read_result
from tools.market_tools import TOOLS, ask_source

WHO = {"savings": "rate-search", "bonus": "rate-search", "loans": "document-analysis", "credit_unions": "register-reader"}
OLD_SYNTHESIS = """You write a report for Reedmoor Bank, a small bank. The message has the results of each area. Write one line for each area, \
starting with its name."""


def old_ask(name: str, args: dict) -> dict:
    for _ in range(3):
        try:
            raw = ask_source(name, args)
        except TimeoutError:
            continue
        if READERS[name](raw) is None:
            return ok({"results": raw["hits"] if name == "search_rates" else [raw]})
    return fail(json.dumps({"error": "search failed"}))


def old_report(client, questions: dict[str, str], log) -> str:
    results = {}
    for area, question in questions.items():
        agent = TEAM[WHO[area]]
        run = run_agent(client, f"{question}\nTask: Find out.", system=agent.system, tools=[TOOLS[agent.tool]], call_tool=old_ask)
        # Step 1: The old way: generic error statuses hide valuable context.
        #
        #   This is the "before" picture, kept so you can see what goes wrong. Every failure comes back as the same "search failed". A source that is down, a wrong query, a text that is too long and a missing right to read all look alike. So the coordinator has no clue what happened, and can't choose a sensible next move.
        #
        #   Good practice: return a failed tool call to Claude as an error with its kind and details (timeout, bad input, no access), so it can choose a sensible next move.
        #   Bad practice: answering every failure with the same "search failed", then making it an empty list, as old_report.py does: a failed area reads as "nothing found".
        #
        #   There is no fix in this step: it only shows the problem, and Steps 2 to 7 are the fix. old_report(client, questions, log) runs the old team, whose old_ask(name, args) answers any failure with fail({"error": "search failed"}).
        # The last tool result of the area: the old "search failed", or the results.
        last = read_result(run.calls[-1].result) if run.calls else {}
        # .get("results", []) turns that error into an empty list, so the error is lost a second time: now not even the fact that there was one is left.
        results[area] = last.get("results", [])
        log(f"[1] {area}: {last.get('error', 'answered')}, goes on as {len(results[area])} results")
    # The synthesis gets only lists, so a failed area reads like an area where nothing was found.
    report = ask(client, OLD_SYNTHESIS, json.dumps(results)) or "[no report]"
    log("report:\n" + "\n".join(f"  {line}" for line in report.splitlines()))
    return report
