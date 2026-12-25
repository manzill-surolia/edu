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


# old_report(): the report as it was: every error ends as an empty list.
#   def old_report(...)        makes a function with this name
#   client                     the connection to the model
#   questions: dict[str, str]  input: each area -> its question
#   log                        input: the function that prints the log
#   -> str                     returns the report, as one text
def old_report(client, questions: dict[str, str], log) -> str:
    # {} is an empty dict. It will hold: area -> the results that go on.
    results = {}

    # We go through the areas of the question, one subagent after the other.
    #   questions.items()          pairs: an area and its question
    #   for area, question in ...  takes each pair apart into two names
    for area, question in questions.items():
        # The subagent for this area, found in two look-ups.
        #   WHO[area]  the name of the area's subagent: "rate-search"
        #   TEAM[...]  the Subagent object with that name
        agent = TEAM[WHO[area]]

        # run_agent() is the loop: the model asks for its tool until it is done.
        #   f"{question}\nTask: ..."   the area's question, then the task
        #   system=agent.system        the subagent's instructions
        #   tools=[TOOLS[agent.tool]]  a list with its one tool
        #   call_tool=old_ask          the old function that runs the tool
        #                              (no (): passed on, not called)
        run = run_agent(client, f"{question}\nTask: Find out.", system=agent.system, tools=[TOOLS[agent.tool]], call_tool=old_ask)

        #   Good practice: return a failed tool call to the model as an error with its kind and details (timeout, bad input, no access), so it can choose a sensible next move.

        #   Bad practice: answering every failure with the same "search failed", then making it an empty list, as old_report.py does: a failed area reads as "nothing found".

        # Step 1:

        # If the subagent made a call, we keep the data of its last one: {"error": "search failed"} when it failed.
        #   run.calls[-1]     [-1] takes the last call of the run
        #   .result           the tool result of that call
        #   read_result(...)  reads its JSON text back into a dict
        if run.calls:
            last = read_result(run.calls[-1].result)
        else:
            # If not, no call was made, and last is an empty dict.
            last = {}

        # .get("results", []) turns that error into an empty list, so the error is lost a second time: now not even the fact that there was one is left.
        results[area] = last.get("results", [])

        # We log what the last call said, and how many results go on.
        #   last.get('error', 'answered')  "search failed", or 'answered'
        #   len(results[area])             the count: 0 after an error
        log(f"[1] {area}: {last.get('error', 'answered')}, goes on as {len(results[area])} results")

    # The synthesis gets only lists, so a failed area reads like an area where nothing was found.
    #   json.dumps(results)  writes the dict as JSON text: the message
    #   ask(...)             one call to the model: its text, or None
    #   or "[no report]"     this text when no answer came back
    report = ask(client, OLD_SYNTHESIS, json.dumps(results)) or "[no report]"

    # We start an empty list for the report's lines, each with two spaces in front.
    report_lines = []

    # We go through the report's lines; splitlines() cuts the text at each line break.
    for line in report.splitlines():
        # append() adds the line with two spaces in front of it (an f-string).
        report_lines.append(f"  {line}")

    # "\n".join() puts the lines together again, with a line break between them.
    report_text = "\n".join(report_lines)

    # We log the report under the word "report:".
    log("report:\n" + report_text)

    # We return the report.
    return report
