"""An explorer: it reads the code for one question, hands over a short answer.

It is a subagent with a conversation of its own.
  - The files it reads stay there.
  - What it finds goes into the notes at once, through save_finding,
    after code has compared the quote with the file.
"""

from __future__ import annotations

import json
import re

from agent.loop import run_agent
from context.case_facts import quiet
from errors.error_form import one_line
from exploration.manifest import Manifest
from tools.bank_tools import fail, ok
from tools.code_tools import LOOK, SAVE, missing

MOST_ROUNDS = 25  # replies of one explorer. A narrow question needs far fewer
SHORTEST_QUOTE, LONGEST_FINDING = 10, 200  # characters
NOTHING_SAVED = "This explorer has saved none. Rely on its answer only if a finding in the notes shows the same."

EXPLORER = """You answer one question about the code of CORE2, the core system of Reedmoor Bank, a small bank. The message has the notes \
of earlier explorers, then your question. Don't look up again what stands in the notes.

Search first, then read only the files that matter. Save a finding as soon as a file shows it, before you read on: the conversation \
can break off at any moment, and then only saved findings are left. Write down what this code does, never what such code usually does.

End with the answer to your question, in one or two short sentences."""


class Explorer:
    """One question on its way through the code."""

    def __init__(self, manifest: Manifest, entry: dict, log=quiet):
        self.manifest, self.entry, self.log = manifest, entry, log
        self.read: set[str] = set()  # the files of this conversation
        self.saved: list[str] = []  # what it hands over

    def call_tool(self, name: str, args: dict) -> dict:
        if name == "save_finding":
            return self.save(args)
        result = self.manifest.code.call_tool(name, args)
        if name == "read_file" and not result["isError"]:
            file = self.manifest.code.name_of(args["file"])
            self.read.add(file)
            self.manifest.opened(self.entry, file)
        return result

    # We define save(): it runs the save_finding tool: it checks one finding against the file and writes it into the notes, and returns a tool result dict.
    def save(self, args: dict) -> dict:
        # missing(SAVE, args) names the first input that isn't there, or ''; if one is missing (`:=` stores it and checks it), nothing is saved.
        if wrong := missing(SAVE, args):
            return fail(f"Not saved: {wrong}")

        # We give the code folder a short name, code.
        code = self.manifest.code

        # code.name_of() gives one name for the file (also for ./orders/intake.py), inside try, because it raises ValueError when there is no such Python file.
        try:
            file = code.name_of(args["file"])
        except ValueError as no:
            # No such file: we return fail() with the reason, and nothing is saved.
            return fail(f"Not saved: {no}")

        # one_line() puts each input on one line; removesuffix("()") drops brackets after a function name (three names set on one line).
        where, quote, finding = one_line(args["where"]).removesuffix("()"), one_line(args["quote"]), one_line(args["finding"])

        #   Good practice: have the model save each finding to a notes file the moment it is made, with a quote that code checks is really in the file.

        #   Bad practice: keeping findings only in the conversation, or saving them unchecked: a break loses them, and a guess about "such code" passes as a fact.

        # Step 3:

        # self.problem() checks the finding: the file was read and is unchanged, the quote is long enough and stands in it, so does `where`, and the finding is short enough; it returns why not, or ''.
        wrong = self.problem(file, where, quote, finding)

        # We log whether it was saved (an `if … else` inside the f-string picks the words), with the file and the place.
        self.log(f"[3] {f'NOT saved, {wrong}' if wrong else 'saved'}: {file}, {where}")

        # A finding without proof goes back to the model as fail(...) with the reason, and stays out of the notes.
        if wrong:
            return fail(f"Not saved: {wrong}.")

        # manifest.add({...}) writes it to disk at once, with code.version(file), so a later run can tell whether it still holds.
        self.manifest.add({"file": file, "version": code.version(file), "where": where, "quote": quote, "finding": finding})

        # self.saved is what this explorer hands up to the coordinator at the end.
        self.saved.append(f"{file}, {where}: {finding}")

        # We return ok() with the file and place that were saved.
        return ok({"saved": f"{file}, {where}"})

    def problem(self, file: str, where: str, quote: str, finding: str) -> str:
        """Why a finding is not written down, or ''."""
        code, name = self.manifest.code, where.split(".")[-1]  # of Class.method the method
        if file not in self.read:
            return "you have not read this file"
        if code.version(file) != self.entry["files"][file]:
            return "the file has changed since you read it, so read it again"
        if len(quote) < SHORTEST_QUOTE:
            return f"the quote needs {SHORTEST_QUOTE} characters or more"
        if quote not in one_line(code.text(file)):
            return "the quote is not in the file"
        if not name or not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", code.text(file)):
            return f"there is no {where} in the file"
        return f"the finding has {len(finding)} characters, {LONGEST_FINDING} at most" if len(finding) > LONGEST_FINDING else ""


#   Good practice: start each new subagent with the findings so far in its first message, because a subagent sees only the prompt it is given.

#   Bad practice: sending a new subagent only its question: it repeats the reading earlier agents already did, and spends time and tokens on what is known.

# We define explore(): it sends one explorer with one question, and returns the tool result for the coordinator (a dict).
def explore(client, manifest: Manifest, question: str, log=quiet) -> dict:
    # Step 2:

    # manifest.text() is the notes so far, as text; manifest.start(question) gives the question's entry (a question that broke off keeps its number).
    notes, entry = manifest.text(), manifest.start(question)

    # We log the question's number, how long the notes in front of it are (`:,` writes 1,234), and the question.
    log(f"[2] question {entry['number']}, {len(notes):,} characters of notes in front: {question}")

    # Explorer(manifest, entry, log) runs the explorer's tools: it notes each file read, and saves findings through save_finding.
    explorer = Explorer(manifest, entry, log)

    # run_agent(client, notes and question, system=EXPLORER, tools=[*LOOK, SAVE], ...) is the explorer's own conversation, MOST_ROUNDS (25) replies at most.
    run = run_agent(client, f"{notes}\n\nYOUR QUESTION\n{question}", system=EXPLORER, tools=[*LOOK, SAVE],
                    call_tool=explorer.call_tool, max_rounds=MOST_ROUNDS)

    # An explorer that broke off still hands up what it saved, as fail() with the reason and its findings, so nothing it found is lost.
    if not run.finished:
        return fail(json.dumps({"error": f"the explorer broke off: {run.stopped_by}", "findings": explorer.saved}))

    #   Good practice: let a subagent do the heavy reading in its own context and return only a short answer and its findings, so the coordinator's context stays small.

    #   Bad practice: handing a subagent's whole transcript up to the coordinator: it undoes the point of delegating, and the coordinator's context fills with raw files.

    # Step 4:

    # The result is ok() with the short answer (manifest.answer() saves it, cut to LONGEST_ANSWER) and the findings saved, or NOTHING_SAVED if there are none.
    result = ok({"answer": manifest.answer(entry, run.answer), "findings": explorer.saved or NOTHING_SAVED})

    # Code measures what the explorer read (the texts of all its tool results) against what it hands over (this one result), from the calls it really made.
    read, handed = (sum(len(r["content"][0]["text"]) for r in results) for results in ([call.result for call in run.calls], [result]))

    # We log both sizes.
    log(f"[4] its explorer has read {read:,} characters and hands over {handed}")

    # We return the result for the coordinator.
    return result
