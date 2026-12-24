"""The three subagents, and what they repair before they report.

A subagent answers one task with one source.
  - Its calls go through Sources: an error gets its form, a short
    trouble is waited out, and everything is written down.
  - What can't be repaired here goes up.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from agent.loop import run_agent
from context.case_facts import quiet
from errors.coverage import Area, as_call
from errors.error_form import after_tool, error
from tools.bank_tools import fail, read_result
from tools.market_tools import MOST_TOKENS, TOOLS, ask_source, wrong_input

TRIES = 3  # the first call and two more

RULES = """You work for a report of Reedmoor Bank, a small bank. Answer the task in at most three short sentences, only with figures from \
your tool. An empty list is an answer: there is nothing. An error is not: say then which call got no answer.

An error has a category. validation: correct the input and call again. Every other category: don't make the call again, that was \
done for you where it can help. context_exceeded: don't choose chapters yourself. Say that the text is too long, the coordinator \
decides what is needed."""


@dataclass(frozen=True)
class Subagent:
    does: str  # for the coordinator, who chooses
    tool: str

    @property
    def system(self) -> str:
        return f"{RULES}\n\nYou are the subagent that {self.does}"


TEAM = {
    "rate-search": Subagent("searches the rate portal for the offers of other banks.", "search_rates"),
    "document-analysis": Subagent("reads market studies from the library. For several chapters it asks for each one.", "read_document"),
    "register-reader": Subagent("reads tables of the supervisor's register.", "read_register"),
}


class Sources:
    """One subagent's way to its source."""

    def __init__(self, area: Area, given_up: dict[str, dict], log=quiet, wait=quiet):
        self.area, self.log, self.wait = area, log, wait  # with real sources: wait=time.sleep
        self.given_up = given_up  # call -> its error. One list for the whole report
        self.room = MOST_TOKENS
        self.got: dict[str, object] = {}  # call -> its data. What this subagent has an answer to

    def call_tool(self, name: str, args: dict) -> dict:
        if wrong := wrong_input(name, args):
            return fail(wrong)
        args = {field: args[field].strip() for field in TOOLS[name]["input_schema"]["required"]}
        call = as_call(name, args)
        if call in self.given_up:  # the source has said its last word, so it isn't asked again
            result = fail(json.dumps(self.given_up[call] | {"partial_results": [*self.got]}))
        else:
            result = self.ask(name, args)
        data = read_result(result)
        if result["isError"]:
            if data["category"] != "context_exceeded":  # a text that is too long here can fit into another subagent
                self.given_up[call] = data
            if call not in self.area.answers:
                self.area.errors[call] = data
            return result
        wrong_before = [earlier for earlier, problem in self.area.errors.items() if problem["category"] == "validation"]
        self.area.answered(name, args, data)
        if any(earlier not in self.area.errors for earlier in wrong_before):
            self.log(f"[3] {self.area.name}, with a corrected input: {self.area.answers[call][1]}")
        self.got[call] = data
        self.room -= data.get("tokens", 0) if isinstance(data, dict) else 0
        return result

    def ask(self, name: str, args: dict) -> dict:
        """One call, made again only when that can help."""
        # Step 3: Implement local recovery for transient failures.
        #
        #   Some failures go away on their own: a timeout or a busy server may answer if we simply ask again a moment later.
        #   These are transient failures.
        #   Other failures won't change by waiting: a wrong input, a missing right to read, a text that is too long.
        #   Retrying those only wastes time.
        #
        #   So the subagent repairs what it can by itself, and will only propagate errors it cannot resolve, with what was attempted and its partial results.
        #
        #   Subagent.ask(name, args) calls ask_source(name, args, self.room) up to TRIES (3) times.
        #   After each try, after_tool(...) from Step 2 says what the reply was.
        #   If the error is_retryable, the subagent waits 1 second, then 2 seconds (longer if the source asked for it with retry_after), and calls again.
        #   Any other error ends the loop at once and goes up to the coordinator; a wrong input goes back to Claude, who can correct it.
        for attempt in range(1, TRIES + 1):
            try:
                raw = ask_source(name, args, self.room)
            except TimeoutError as slow:
                raw = slow
            result = after_tool(name, args, raw, attempt, self.got)
            problem = read_result(result) if result["isError"] else {}
            if problem and attempt == 1:
                self.log(f"[2] {self.area.name}: {problem['raw_error']} -> {problem['category']}")
            if not problem.get("is_retryable"):
                break
            if attempt < TRIES:
                self.wait(max(2 ** (attempt - 1), raw.get("retry_after", 0) if isinstance(raw, dict) else 0))
        if attempt > 1:
            self.log(f"[3] {self.area.name}, the same call again: {'still no answer' if problem else 'answered'} at try {attempt}")
            if not problem:  # solved, but on record: a source that is often down should not stay unnoticed
                self.area.repaired.append(f"{as_call(name, args)}: transient, answered at try {attempt}")
        return result


def run_subagent(client, who: str, task: str, area: Area, given_up: dict[str, dict], log=quiet, wait=quiet) -> None:
    """Give one task to one subagent. What came of it stands in the area."""
    sources = Sources(area, given_up, log, wait)
    run = run_agent(client, f"{area.question}\nTask: {task}", system=TEAM[who].system, tools=[TOOLS[TEAM[who].tool]], call_tool=sources.call_tool)
    if not run.finished:  # its data are kept, only its summary is missing
        area.errors[who] = error("broken_off", who, {"task": task}, f"stopped by {run.stopped_by}", partial_results=sources.got)
        area.findings += [f"{call}, not summed up: {json.dumps(data)}" for call, data in sources.got.items() if data]
        return
    if sources.got:  # a new subagent makes up for one that broke off, but only when it has asked the source
        area.repair(who)
    if any(sources.got.values()):  # words that rest on no source are no finding
        area.findings.append(run.answer)
