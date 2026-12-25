"""What the exploration knows, in two files on disk.

  manifest.json   the state for the program: findings, questions,
                  and the version of every file that was read
  findings.md     the same as a short text: it starts every request,
                  and people can read it

Code writes both after every change.
  - So a conversation can end at any moment, and nothing found is lost.
  - They are scratchpad files for persisting key findings across
    context boundaries: a crash, a new process, a new day.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from errors.error_form import one_line
from tools.code_tools import CodeFolder

LONGEST_ANSWER = 400  # characters that an explorer's answer may add to the notes
KEYS = ("questions", "findings", "changed", "files_there")

# Names for the types below, from the inside out.
# The names of files, in a list: ["orders/double.py"]
Files = list[str]

# What drop_changed() gives back: the changed files, then two counts.
Dropped = tuple[Files, int, int]


def write(path: Path, text: str) -> None:
    """Write a second file, then rename it. A crash can't leave half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    second = path.with_name(path.name + ".new")
    second.write_text(text, encoding="utf-8")
    os.replace(second, path)


class Manifest:
    """The notes of one exploration."""

    # __init__(): sets up the notes of one exploration, and loads manifest.json if it is there.
    #   def __init__(...)  runs when Manifest(folder, code) makes the object
    #   self               the new Manifest object
    #   folder: Path       input: the folder where the two files go
    #   code: CodeFolder   input: the code base that the notes are about
    def __init__(self, folder: Path, code: CodeFolder):
        # We keep the path of manifest.json, and the code base.
        #   self.path, self.code = A, B     fills two names at once
        #   Path(folder) / "manifest.json"  A: the file's path in the folder
        #                                   (/ joins the parts of a path)
        #   code                            B: the code base, as it came in
        self.path, self.code = Path(folder) / "manifest.json", code

        # Each question is a dict: its number, the question, the files read (name -> version as it was read), and its answer ('' = not yet).
        self.questions: list[dict] = []

        # Each finding is a dict: file, version, where, quote, finding.
        self.findings: list[dict] = []

        # The files that were read once and are different now.
        self.changed: list[str] = []

        # code.files() lists the files there now, to notice new ones later.
        self.files_there = code.files()

        #   Good practice: write an agent's progress to a file at a known path as it works, so a new run can load it after a crash and ask only what is still open.

        #   Bad practice: keeping progress only in the running process: a lost connection ends every conversation, and all the findings must be found again.

        # Step 5:

        # If manifest.json is there from an earlier run (is_file()), we load it.
        if self.path.is_file():
            # We read it inside try, because the file may be broken.
            try:
                # We read the file, and turn its text back into a dict.
                #   self.path.read_text(...)  the whole file as one text
                #   encoding="utf-8"          how its letters are stored
                #   json.loads(...)           reads the JSON text: a dict
                state = json.loads(self.path.read_text(encoding="utf-8"))

                # Every question with its answer, every finding (also of an explorer that never finished) and the files seen come back.
                #   for key in KEYS     goes through the four names in KEYS:
                #                       "questions", "findings", ...
                #   state[key]          what the file has under that name
                #   A, B, C, D = (...)  fills four names, in the same order
                self.questions, self.findings, self.changed, self.files_there = (state[key] for key in KEYS)

            # A file that can't be read stops the run with a clear message, rather than going on from half the notes.
            #   except (...) as problem  catches three kinds of error,
            #                            and names the one that came problem
            #   raise ValueError(...)    stops with an error of our own
            #   from None                hides the first error
            except (KeyError, TypeError, ValueError) as problem:
                raise ValueError(f"{self.path} can't be read ({problem}). Delete it to start again") from None

    # save(): writes the scratchpad files manifest.json and findings.md; start, opened, add, answer, drop_changed and finish all call it, so the notes on disk are never behind.
    #   def save(self)  a function whose only input is the object
    #   -> None         returns nothing: it writes the two files
    def save(self) -> None:
        # We write the state to manifest.json, as JSON text.
        #   for key in KEYS            goes through the four names in KEYS
        #   getattr(self, key)         reads self.questions and the others
        #   {key: ... for ...}         a dict: each name -> its value
        #   json.dumps(..., indent=1)  writes it as JSON text, a line for
        #                              each entry
        #   write(self.path, ...)      puts the text in the file; a crash
        #                              can't leave half a file behind
        write(self.path, json.dumps({key: getattr(self, key) for key in KEYS}, indent=1))

        # We write the same notes as a text to findings.md (in Claude Code, a line @exploration-state/findings.md in CLAUDE.md loads such notes).
        #   self.path.with_name("findings.md")  the same folder, this name
        #   self.text()                         the notes as one text
        #   + "\n"                              adds a line break at the end
        write(self.path.with_name("findings.md"), self.text() + "\n")

    # --- what the explorers bring

    def start(self, question: str) -> dict:
        """The entry of a question. One that broke off keeps its number."""
        entry = next((q for q in self.questions if q["question"] == question), None)
        if entry is None:
            entry = {"number": max((q["number"] for q in self.questions), default=0) + 1, "question": question, "files": {}, "answer": ""}
            self.questions.append(entry)
            self.save()
        return entry

    def opened(self, entry: dict, file: str) -> None:
        entry["files"][file] = self.code.version(file)
        self.changed = [name for name in self.changed if name != file]
        self.save()

    def add(self, finding: dict) -> None:
        """A newer finding about the same line takes the place of the older one."""
        line = (finding["file"], finding["quote"])
        self.findings = [f for f in self.findings if (f["file"], f["quote"]) != line] + [finding]
        self.save()

    def answer(self, entry: dict, answer: str) -> str:
        answer = one_line(answer)
        entry["answer"] = answer if len(answer) <= LONGEST_ANSWER else f"{answer[:LONGEST_ANSWER]} (cut, it had {len(answer)} characters)"
        self.save()
        return entry["answer"]

    # --- what is still true

    #   Good practice: store each finding with a fingerprint of the file it came from, and drop it when the file changes, so the model never builds on code that is gone.

    #   Bad practice: reusing yesterday's notes after the code changed: an answer built on them describes a version of orders/double.py that no longer exists.

    # drop_changed(): drops what rests on files that have changed since.
    #   def drop_changed(self)  a function whose only input is the object
    #   -> Dropped              returns three values: the changed files,
    #                           then how many findings and answers went
    def drop_changed(self) -> Dropped:
        # Step 7:

        # We collect every pair (file, version) that the notes rest on: a version is a fingerprint of the file's text.
        #   {(f["file"], f["version"]) ...}   a set of pairs, one for each
        #                                     finding: file and version
        #   A | B                             one set with the pairs of both
        #   {pair for q in ... for pair ...}  goes through the questions,
        #                                     then the files of each one
        #   q["files"].items()                pairs: a file, and its version
        #                                     when the question read it
        read = {(f["file"], f["version"]) for f in self.findings} | {pair for q in self.questions for pair in q["files"].items()}

        # The pairs that are old: the file is different today.
        #   for file, version in read  splits each pair into two names
        #   self.code.version(file)    the file's fingerprint today
        #   if ... != version          keeps a pair when the two differ
        #   {(file, version) for ...}  the old pairs, as a new set
        old = {(file, version) for file, version in read if self.code.version(file) != version}

        # The changed files, each one once, in order.
        #   for file, _ in old  splits each pair; _ is the version,
        #                       which is not needed here
        #   {file for ...}      a set of the file names: each one once
        #   sorted(...)         a list of them, in alphabetical order
        changed = sorted({file for file, _ in old})

        # The findings on an old version are taken out: we keep only the others.
        #   [f for f in self.findings ...]  a new list of findings
        #   (f["file"], f["version"])       the pair of one finding
        #   if ... not in old               keeps it if its pair is not old
        findings = [f for f in self.findings if (f["file"], f["version"]) not in old]

        # The questions whose answer no longer counts: a file they read has changed.
        #   [q for q in self.questions ...]  a new list of questions
        #   if q["answer"]                   only those with an answer
        #   set(q["files"].items())          the pairs the question read
        #   old & ...                        the pairs that both sets have;
        #                                    one or more: the answer is old
        answers = [q for q in self.questions if q["answer"] and old & set(q["files"].items())]

        # We go through every question's entry.
        for entry in self.questions:
            # An answer that no longer counts is emptied, so the question is open again.
            #   "" if entry in answers  an empty text for such a question
            #   else entry["answer"]    for the others, the answer as it is
            entry["answer"] = "" if entry in answers else entry["answer"]

            # Its old file versions are taken out of its files, so they no longer count as read.
            #   entry["files"].items()    pairs: each file and its version
            #   for file, version in ...  splits each pair into two names
            #   if ... not in old         keeps a pair that is not old
            #   {file: version for ...}   the dict again, from the rest
            entry["files"] = {file: version for file, version in entry["files"].items() if (file, version) not in old}

        # We count the dropped findings, keep the rest, and add the files to self.changed, which puts them in the notes as CHANGED.
        #   gone, ..., self.changed = A, B, C   fills three names at once
        #   len(self.findings) - len(findings)  A: how many were dropped
        #   findings                            B: the findings we keep
        #   {*changed, *self.changed}           a set: files of both lists
        #   sorted(...)                         C: the set as a sorted list
        gone, self.findings, self.changed = len(self.findings) - len(findings), findings, sorted({*changed, *self.changed})

        # self.save() writes both files.
        self.save()

        # We return the changed files, how many findings went, and how many answers.
        return changed, gone, len(answers)

    def new_files(self) -> list[str]:
        return [file for file in self.code.files() if file not in self.files_there]

    def finish(self) -> None:
        """The coordinator has its answer, so what is still open was not needed. The next question starts without it."""
        self.questions = [q for q in self.questions if q["answer"]]
        self.changed, self.files_there = [], self.code.files()
        self.save()

    # --- the notes as text

    def text(self) -> str:
        noted = {f["file"] for f in self.findings}
        lines = ["NOTES ABOUT THE CODE"]
        for q in (q for q in self.questions if q["answer"]):
            lines += [f"{q['number']}. {q['question']}", f"   {q['answer']}"]
        lines += [f"- {f['file']}, {f['where']}: {f['finding']}" for f in self.findings]
        for q in (q for q in self.questions if not q["answer"]):
            rest = [file for file in q["files"] if file not in noted]
            lines.append(f"NOT ANSWERED {q['number']}. {q['question']}" + (f" Opened, but nothing noted: {', '.join(rest)}" if rest else ""))
        lines += [f"CHANGED since it was read: {file}" + ("" if self.code.version(file) else " (it is gone)") for file in self.changed]
        lines += [f"NEW, nobody has read it: {file}" for file in self.new_files()]
        return "\n".join(lines if len(lines) > 1 else [*lines, "(none yet)"])
