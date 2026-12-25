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

    #   Good practice: retry only transient failures (timeouts, busy servers) in code, with a short wait, and pass any other error up to the model with what was tried.

    #   Bad practice: retrying every error the same way: a wrong input or a missing right to read fails again each time, and only wastes time and tokens.

    # ask(): makes one call to the source, and again only when that can help.
    #   def ask(...)  makes a function with this name
    #   self          the Sources object it works on
    #   name: str     input: the tool's name, "read_document"
    #   args: dict    input: the call's input, {"document": "MS-26", ...}
    #   -> dict       returns the tool result: an answer, or the error
    def ask(self, name: str, args: dict) -> dict:
        # Step 3:

        # We try at most TRIES times; attempt counts 1, 2, 3 (range stops before TRIES + 1).
        for attempt in range(1, TRIES + 1):
            # We ask the source inside try, because a source that doesn't answer raises TimeoutError.
            #   try: ...            runs the call, and watches for an error
            #   ask_source(...)     returns what the source said, unchanged
            #   self.room           the tokens that still fit in the request
            #   except ... as slow  catches a TimeoutError and names it slow
            try:
                raw = ask_source(name, args, self.room)
            except TimeoutError as slow:
                # A timeout is a reply too: we keep the TimeoutError itself as raw, and Step 2 reads it as an access failure.
                raw = slow

            # after_tool() from Step 2 says what the reply was: a result, or an error with its category.
            #   name, args  the tool and its input: what was attempted
            #   raw         the source's reply, or the TimeoutError
            #   attempt     the number of this try: 1, 2 or 3
            #   self.got    what this subagent has an answer to so far
            result = after_tool(name, args, raw, attempt, self.got)

            # If the result is an error (result["isError"] is True), read_result() reads its JSON text into a dict: {"category": ...}.
            if result["isError"]:
                problem = read_result(result)
            else:
                # If not, the source answered, and problem is an empty dict.
                problem = {}

            # On the first try only, we log the error's words and the category they were given.
            if problem and attempt == 1:
                self.log(f"[2] {self.area.name}: {problem['raw_error']} -> {problem['category']}")

            # Only a transient error is worth another try; an answer, or any other error, ends the loop at once with break (get() gives None if the key is missing).
            if not problem.get("is_retryable"):
                break

            # If no tries are left, we leave the loop with break: there is no point in waiting before a call that won't come.
            if attempt >= TRIES:
                break

            # Our own wait doubles each time: 1 second at try 1, 2 at try 2 (2 ** (attempt - 1), where ** is "to the power of").
            our_wait = 2 ** (attempt - 1)

            # If the source's reply is a dict, we read the wait it asked for, "retry_after", with get(); 0 when it asked for none.
            if isinstance(raw, dict):
                source_wait = raw.get("retry_after", 0)
            else:
                # If not (a TimeoutError has no fields), the source asked for no wait: 0.
                source_wait = 0

            # max() takes the larger of the two waits, so we never wait less than the source asked for.
            seconds = max(our_wait, source_wait)

            # self.wait() waits that many seconds; then the loop calls again.
            self.wait(seconds)

        # If the call was made more than once, we note how it ended.
        if attempt > 1:
            # If problem still holds an error, the last try got no answer either.
            if problem:
                how_it_ended = "still no answer"
            else:
                # If not (problem is an empty dict), the source answered at the last try.
                how_it_ended = "answered"

            # We log how it ended, and at which try: "[3] savings, the same call again: answered at try 2".
            self.log(f"[3] {self.area.name}, the same call again: {how_it_ended} at try {attempt}")

            # Solved, but on record: a source that is often down should not stay unnoticed, so we append it to area.repaired.
            #   not problem            true when the last try got an answer
            #   as_call(name, args)    the call in words: "search_rates ..."
            #   .repaired.append(...)  adds the text to the area's list
            if not problem:
                self.area.repaired.append(f"{as_call(name, args)}: transient, answered at try {attempt}")

        # Back to the model goes an answer, or an error the subagent cannot resolve; a wrong input can be corrected there.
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
