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

    def save(self, args: dict) -> dict:
        if wrong := missing(SAVE, args):
            return fail(f"Not saved: {wrong}")
        code = self.manifest.code
        try:
            file = code.name_of(args["file"])
        except ValueError as no:
            return fail(f"Not saved: {no}")
        where, quote, finding = one_line(args["where"]).removesuffix("()"), one_line(args["quote"]), one_line(args["finding"])
        # Step 3: Maintain scratchpad files recording key findings: save each one the moment it is made, only with proof.
        #
        #   A conversation can break off at any moment, and then only what was written down is left. And a finding is only worth keeping when the code shows it: the scripted explorer's first try quotes a line that isn't in desks/phone.py, a guess about what such code usually does.
        #
        #   Good practice: have Claude save each finding to a notes file the moment it is made, with a quote that code checks is really in the file.
        #   Bad practice: keeping findings only in the conversation, or saving them unchecked: a break loses them, and a guess about "such code" passes as a fact.
        #
        #   So save_finding checks the quote against the file, then writes the finding at once into manifest.json and findings.md, with the file's version: Explorer.save(args) does it.
        # problem(file, where, quote, finding) checks that the explorer read the file, it hasn't changed, the quote is in it, the function exists, and the finding is short.
        wrong = self.problem(file, where, quote, finding)
        self.log(f"[3] {f'NOT saved, {wrong}' if wrong else 'saved'}: {file}, {where}")
        # A finding without proof goes back to Claude as fail(...) with the reason, and stays out of the notes.
        if wrong:
            return fail(f"Not saved: {wrong}.")
        # manifest.add({...}) writes it to disk at once, with code.version(file), so a later run can tell whether it still holds.
        self.manifest.add({"file": file, "version": code.version(file), "where": where, "quote": quote, "finding": finding})
        # self.saved is what this explorer hands up to the coordinator at the end.
        self.saved.append(f"{file}, {where}: {finding}")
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


def explore(client, manifest: Manifest, question: str, log=quiet) -> dict:
    """Send one explorer. Returns the tool result for the coordinator."""
    # Step 2: Put the key findings from one exploration phase into the next explorer's initial context.
    #
    #   An explorer is a new subagent and starts empty: it knows nothing of what the explorers before it found. Without the notes, the explorer of question 2 would have to find out again that find_double() is one of the checks; injecting summaries into initial context costs a few hundred characters instead.
    #
    #   Good practice: start each new subagent with the findings so far in its first message, because a subagent sees only the prompt it is given.
    #   Bad practice: sending a new subagent only its question: it repeats the reading earlier agents already did, and spends time and tokens on what is known.
    #
    #   So each explorer's first message is the notes so far, the text of findings.md, then its one question: explore(client, manifest, question, log) sends it and returns what it hands over.
    # manifest.text() is the notes as text; manifest.start(question) gives the question its entry, or the old one when it broke off before.
    notes, entry = manifest.text(), manifest.start(question)
    log(f"[2] question {entry['number']}, {len(notes):,} characters of notes in front: {question}")
    # Explorer(manifest, entry, log) runs the explorer's tools: it notes each file read, and saves findings through save_finding.
    explorer = Explorer(manifest, entry, log)
    # run_agent(client, notes and question, system=EXPLORER, tools=[*LOOK, SAVE], ...) is the explorer's own conversation, MOST_ROUNDS (25) replies at most.
    run = run_agent(client, f"{notes}\n\nYOUR QUESTION\n{question}", system=EXPLORER, tools=[*LOOK, SAVE],
                    call_tool=explorer.call_tool, max_rounds=MOST_ROUNDS)
    # An explorer that broke off still hands up what it saved, so nothing it found is lost.
    if not run.finished:
        return fail(json.dumps({"error": f"the explorer broke off: {run.stopped_by}", "findings": explorer.saved}))

    # Step 4: Use subagent delegation for isolating verbose exploration output: hand up the answer and findings only.
    #
    #   An explorer may read thousands of characters of code to answer one question, and the coordinator needs a few hundred of them. If all that reading went up, the coordinator's conversation would fill with files, while the main agent coordinates high-level understanding best with only the answers in front of it.
    #
    #   Good practice: let a subagent do the heavy reading in its own context and return only a short answer and its findings, so the coordinator's context stays small.
    #   Bad practice: handing a subagent's whole transcript up to the coordinator: it undoes the point of delegating, and the coordinator's context fills with raw files.
    #
    #   So all the explorer has read ends with its own conversation, and only a short answer and its saved findings go up: explore(client, manifest, question, log) returns them as one tool result.
    # manifest.answer(entry, run.answer) stores the answer, cut to 400 characters; NOTHING_SAVED warns the coordinator when the explorer proved nothing.
    result = ok({"answer": manifest.answer(entry, run.answer), "findings": explorer.saved or NOTHING_SAVED})
    # Code measures what the explorer read against what it hands over, from the calls it really made.
    read, handed = (sum(len(r["content"][0]["text"]) for r in results) for results in ([call.result for call in run.calls], [result]))
    log(f"[4] its explorer has read {read:,} characters and hands over {handed}")
    return result
