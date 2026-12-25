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

    # save(): runs the save_finding tool: one finding, checked, into the notes.
    #   def save(...)  makes a function with this name
    #   self           the Explorer object it works on
    #   args: dict     input: what the model sent with the tool call:
    #                  file, where, quote and finding
    #   -> dict        returns a tool result: saved, or not saved and why
    def save(self, args: dict) -> dict:
        # If one of the four inputs is missing, nothing is saved.
        #   missing(SAVE, args)  the first one missing: "quote is missing",
        #                        or '' when all are there
        #   wrong := ...         names that text wrong, inside the if
        #   if (a text)          true when the text is not empty
        #   fail(...)            a tool result that is marked as an error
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

        # We read the other three inputs, each as one line of text.
        #   where, quote, finding = A, B, C  fills three names at once
        #   args["where"]                    reads an input: "find_double()"
        #   one_line(...)                    line breaks in it become spaces
        #   .removesuffix("()")              cuts "()" off: "find_double"
        where, quote, finding = one_line(args["where"]).removesuffix("()"), one_line(args["quote"]), one_line(args["finding"])

        #   Good practice: have the model save each finding to a notes file the moment it is made, with a quote that code checks is really in the file.

        #   Bad practice: keeping findings only in the conversation, or saving them unchecked: a break loses them, and a guess about "such code" passes as a fact.

        # Step 3:

        # self.problem() checks the finding: the file was read and is unchanged, the quote is long enough and stands in it, so does `where`, and the finding is short enough; it returns why not, or ''.
        wrong = self.problem(file, where, quote, finding)

        # We log whether the finding was saved, with the file and the place.
        #   f"[3] {...}: {file}, {where}"  a text; each { } is filled in
        #   A if wrong else 'saved'        A when wrong holds a reason
        #   f'NOT saved, {wrong}'          A: "NOT saved, " and the reason
        self.log(f"[3] {f'NOT saved, {wrong}' if wrong else 'saved'}: {file}, {where}")

        # A finding without proof goes back to the model as fail(...) with the reason, and stays out of the notes.
        if wrong:
            return fail(f"Not saved: {wrong}.")

        # The finding goes into the notes, and so onto disk, at once.
        #   self.manifest.add(...)  adds it, and writes both note files
        #   {"file": file, ...}     the finding as a dict with five keys
        #   code.version(file)      a fingerprint of the file as it is now,
        #                           so a later run can tell if it changed
        self.manifest.add({"file": file, "version": code.version(file), "where": where, "quote": quote, "finding": finding})

        # append() adds the finding, as one text, to self.saved: what this explorer hands up to the coordinator at the end.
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

# explore(): sends one explorer into the code with one question.
#   def explore(...)    makes a function with this name
#   client              the connection to the model
#   manifest: Manifest  input: the notes of this exploration
#   question: str       input: one narrow question about the code
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> dict             returns a tool result for the coordinator
def explore(client, manifest: Manifest, question: str, log=quiet) -> dict:
    # Step 2:

    # We take the notes so far, and the question's entry in the manifest.
    #   notes, entry = A, B       fills two names at once, in this order
    #   manifest.text()           A: the notes so far, as one text
    #   manifest.start(question)  B: the question's entry, a dict; one that
    #                             broke off before keeps its number
    notes, entry = manifest.text(), manifest.start(question)

    # We log the question's number, the size of the notes, and the question.
    #   entry['number']  the question's number: 1, 2, 3
    #   len(notes)       how many characters the notes have
    #   :,               writes a big number with commas: 1,234
    log(f"[2] question {entry['number']}, {len(notes):,} characters of notes in front: {question}")

    # Explorer(manifest, entry, log) runs the explorer's tools: it notes each file read, and saves findings through save_finding.
    explorer = Explorer(manifest, entry, log)

    # run_agent() is the explorer's own conversation with the model.
    #   f"{notes}\n\n...{question}"   the first message: the notes, an
    #                                 empty line, the words YOUR QUESTION,
    #                                 then the question
    #   system=EXPLORER               the instructions for an explorer
    #   tools=[*LOOK, SAVE]           a new list: the three tools of LOOK
    #                                 (* unpacks them), then save_finding
    #   call_tool=explorer.call_tool  the function that runs a tool (no ()
    #                                 behind it: we pass it on, not call it)
    #   max_rounds=MOST_ROUNDS        25 replies at most, then it breaks off
    run = run_agent(client, f"{notes}\n\nYOUR QUESTION\n{question}", system=EXPLORER, tools=[*LOOK, SAVE],
                    call_tool=explorer.call_tool, max_rounds=MOST_ROUNDS)

    # An explorer that broke off still hands up what it saved, so nothing it found is lost.
    #   not run.finished     true when the model didn't end with an answer
    #   run.stopped_by       why it stopped, such as "round limit"
    #   {"error": ..., ...}  a dict: the reason, and the findings saved
    #   json.dumps(...)      writes that dict as JSON text
    #   fail(...)            a tool result that is marked as an error
    if not run.finished:
        return fail(json.dumps({"error": f"the explorer broke off: {run.stopped_by}", "findings": explorer.saved}))

    #   Good practice: let a subagent do the heavy reading in its own context and return only a short answer and its findings, so the coordinator's context stays small.

    #   Bad practice: handing a subagent's whole transcript up to the coordinator: it undoes the point of delegating, and the coordinator's context fills with raw files.

    # Step 4:

    # The result holds the explorer's short answer and its findings, and no file that it read.
    #   manifest.answer(...)   saves the answer in the notes, cut at 400
    #                          characters, and gives it back
    #   explorer.saved or ...  the findings; with none, NOTHING_SAVED:
    #                          a text that says so
    #   ok({...})              wraps the dict as a tool result
    result = ok({"answer": manifest.answer(entry, run.answer), "findings": explorer.saved or NOTHING_SAVED})

    # We count two sizes, in characters: what the explorer read, and what it hands over.
    #   read, handed = (...)        fills two names, one for each list
    #   for results in (A, B)       goes through two lists of tool results
    #   [call.result for call ...]  A: the result of every tool call that
    #                               the explorer really made
    #   [result]                    B: a list with only the result above
    #   r["content"][0]["text"]     the text inside one tool result
    #   sum(len(...) for r in ...)  adds up the lengths of those texts
    read, handed = (sum(len(r["content"][0]["text"]) for r in results) for results in ([call.result for call in run.calls], [result]))

    # We log both sizes.
    #   {read:,}  the number with commas: 2,319
    #   {handed}  the number as it is: 312
    log(f"[4] its explorer has read {read:,} characters and hands over {handed}")

    # We return the result for the coordinator.
    return result
