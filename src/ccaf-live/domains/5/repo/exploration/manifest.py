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
        # We keep the path of manifest.json in the folder (the / of a Path joins the parts of a path).
        self.path = Path(folder) / "manifest.json"

        # We keep the code base, as it came in.
        self.code = code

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

        # We collect the pair (file, version) of every finding: a version is a fingerprint of the file's text (the braces are a short for loop that makes a set).
        #   {(f["file"], f["version"]) ...}  a set of pairs, one for each
        #                                    finding: file and version
        read_by_findings = {(f["file"], f["version"]) for f in self.findings}

        # We start an empty set for the pairs that the questions read.
        read_by_questions = set()

        # We go through the questions.
        for question in self.questions:
            # For each file the question read, add() puts the pair in the set: the file, and its version when the question read it (items() gives the pairs).
            for pair in question["files"].items():
                read_by_questions.add(pair)

        # We put in read every pair that the notes rest on: | makes one set with the pairs of both.
        read = read_by_findings | read_by_questions

        # We start an empty set for the pairs that are old: the file is different today.
        old = set()

        # We go through the pairs; each one is split into two names, file and version.
        for file, version in read:
            # If the file's fingerprint today, self.code.version(file), differs from the one in the notes, add() puts the pair in old.
            if self.code.version(file) != version:
                old.add((file, version))

        # The changed files, each one once, in order.
        #   for file, _ in old  splits each pair; _ is the version,
        #                       which is not needed here
        #   {file for ...}      a set of the file names: each one once
        #   sorted(...)         a list of them, in alphabetical order
        changed = sorted({file for file, _ in old})

        # The findings on an old version are taken out: we start an empty list for the others, the ones we keep.
        findings = []

        # We go through the findings.
        for finding in self.findings:
            # If the finding's pair (file, version) is not old, append() keeps it.
            if (finding["file"], finding["version"]) not in old:
                findings.append(finding)

        # We start an empty list for the questions whose answer no longer counts: a file they read has changed.
        answers = []

        # We go through the questions.
        for question in self.questions:
            # A question without an answer ('') has none to lose, so continue goes on to the next one.
            if not question["answer"]:
                continue

            # set() makes a set of the pairs this question read: each file and its version (items() gives the pairs).
            pairs_read = set(question["files"].items())

            # If old & pairs_read has a pair (& keeps the pairs that both sets have), the answer rests on an old file: append() adds the question.
            if old & pairs_read:
                answers.append(question)

        # We go through every question's entry.
        for entry in self.questions:
            # If the entry is in answers, its answer no longer counts: we empty it, so the question is open again. The others keep their answer as it is.
            if entry in answers:
                entry["answer"] = ""

            # Its old file versions are taken out of its files, so they no longer count as read: we start an empty dict for the files we keep.
            kept_files = {}

            # We go through the entry's files; items() gives each file and its version as a pair, split into two names.
            for file, version in entry["files"].items():
                # If the pair (file, version) is not old, the file goes into kept_files with its version.
                if (file, version) not in old:
                    kept_files[file] = version

            # The entry's files are now only the ones we kept.
            entry["files"] = kept_files

        # We count the dropped findings: len() of all the findings, less len() of the ones we keep.
        gone = len(self.findings) - len(findings)

        # We keep the rest of the findings in self.findings.
        self.findings = findings

        # We add the changed files to self.changed, which puts them in the notes as CHANGED.
        #   {*changed, *self.changed}  a set: the files of both lists, each
        #                              once (* lays a list's items out)
        #   sorted(...)                the set as a sorted list
        self.changed = sorted({*changed, *self.changed})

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
