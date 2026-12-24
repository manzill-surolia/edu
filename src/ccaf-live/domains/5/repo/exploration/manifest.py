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


def write(path: Path, text: str) -> None:
    """Write a second file, then rename it. A crash can't leave half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    second = path.with_name(path.name + ".new")
    second.write_text(text, encoding="utf-8")
    os.replace(second, path)


class Manifest:
    """The notes of one exploration."""

    # We define __init__(): it sets up the notes of one exploration, kept in manifest.json in folder, about the code in code; if the file is there, it loads it.
    def __init__(self, folder: Path, code: CodeFolder):
        # We keep the path of manifest.json and the code folder (two names set on one line).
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
                # json.loads() turns the file's text back into a dict.
                state = json.loads(self.path.read_text(encoding="utf-8"))

                # Every question with its answer, every finding (also of an explorer that never finished) and the files seen come back, by KEYS (the brackets are a short for loop).
                self.questions, self.findings, self.changed, self.files_there = (state[key] for key in KEYS)
            # A file that can't be read stops the run with a clear message (raise ValueError; `from None` hides the first error), rather than going on from half the notes.
            except (KeyError, TypeError, ValueError) as problem:
                raise ValueError(f"{self.path} can't be read ({problem}). Delete it to start again") from None

    # Writes the scratchpad files manifest.json and findings.md. start, opened, add, answer,
    # drop_changed and finish all call self.save(), so the notes on disk are never behind.
    # In Claude Code, a line @exploration-state/findings.md in CLAUDE.md loads such notes.
    def save(self) -> None:
        write(self.path, json.dumps({key: getattr(self, key) for key in KEYS}, indent=1))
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

    # We define drop_changed(): it drops what rests on files that changed, and returns those files, how many findings and how many answers no longer count.
    def drop_changed(self) -> tuple[list[str], int, int]:
        # Step 7:

        # We collect every (file, version) pair that was used: those of the findings, and those of the files each question read (`|` joins two sets).
        read = {(f["file"], f["version"]) for f in self.findings} | {pair for q in self.questions for pair in q["files"].items()}

        # self.code.version(file) is a fingerprint of the file's text today; a pair with another version is old.
        old = {(file, version) for file, version in read if self.code.version(file) != version}

        # The changed files, each once (a set), in order (sorted()).
        changed = sorted({file for file, _ in old})

        # The findings on an old version are taken out: we keep only the others.
        findings = [f for f in self.findings if (f["file"], f["version"]) not in old]

        # The answers whose files have changed no longer count (`&` keeps what the two sets share).
        answers = [q for q in self.questions if q["answer"] and old & set(q["files"].items())]

        # We go through every question's entry.
        for entry in self.questions:
            # An answer that no longer counts is emptied (''), so the question is open again.
            entry["answer"] = "" if entry in answers else entry["answer"]

            # Its old file versions are taken out of its files (the braces are a short for loop that builds a dict), so they no longer count as read.
            entry["files"] = {file: version for file, version in entry["files"].items() if (file, version) not in old}

        # We count the dropped findings, keep the rest, and add the files to self.changed, which puts them in the notes as CHANGED (three names set on one line).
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
