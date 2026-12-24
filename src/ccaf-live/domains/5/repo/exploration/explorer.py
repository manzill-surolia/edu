"""
D5.4 · An explorer: it reads the code for one question, and hands over a short answer

It is a subagent with a conversation of its own. The files it reads stay there. What it finds goes into the notes at once,
through save_finding, and only after code has compared the quote with the file.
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
        # Step 3: Write a finding down the moment it is made, and only with proof. The quote has to stand in the file, so
        # a guess about what such code usually does can't get into the notes. Its version tells later if it still holds.
        wrong = self.problem(file, where, quote, finding)
        self.log(f"[3] {f'NOT saved, {wrong}' if wrong else 'saved'}: {file}, {where}")
        if wrong:
            return fail(f"Not saved: {wrong}.")
        self.manifest.add({"file": file, "version": code.version(file), "where": where, "quote": quote, "finding": finding})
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
    # Step 2: Put the notes in front of the question. An explorer starts with an empty conversation, so this is how it
    # knows what the ones before it have found. It costs a few hundred characters, not the files they have read.
    notes, entry = manifest.text(), manifest.start(question)
    log(f"[2] question {entry['number']}, {len(notes):,} characters of notes in front: {question}")
    explorer = Explorer(manifest, entry, log)
    run = run_agent(client, f"{notes}\n\nYOUR QUESTION\n{question}", system=EXPLORER, tools=[*LOOK, SAVE],
                    call_tool=explorer.call_tool, max_rounds=MOST_ROUNDS)
    if not run.finished:
        return fail(json.dumps({"error": f"the explorer broke off: {run.stopped_by}", "findings": explorer.saved}))

    # Step 4: Hand over the answer and the findings, nothing else. Everything that the explorer has read ends with its
    # conversation, so the coordinator keeps its view of the whole, however many files are read.
    result = ok({"answer": manifest.answer(entry, run.answer), "findings": explorer.saved or NOTHING_SAVED})
    read, handed = (sum(len(r["content"][0]["text"]) for r in results) for results in ([call.result for call in run.calls], [result]))
    log(f"[4] its explorer has read {read:,} characters and hands over {handed}")
    return result
