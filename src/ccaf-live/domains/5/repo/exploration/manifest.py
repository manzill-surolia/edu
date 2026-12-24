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

    def __init__(self, folder: Path, code: CodeFolder):
        self.path, self.code = Path(folder) / "manifest.json", code
        self.questions: list[dict] = []  # number, question, files (name -> version as it was read), answer ('' = not yet)
        self.findings: list[dict] = []  # file, version, where, quote, finding
        self.changed: list[str] = []  # files that were read once and are different now
        self.files_there = code.files()  # to notice new ones later
        # Step 5: Use structured state persistence for crash recovery: load the manifest an earlier process left.
        #
        #   When the connection is lost during question 3, the process ends, and every conversation with it. What was found must not go too: each finding was already exported to manifest.json, a known location, so a new process can go on from there.
        #
        #   Good practice: write an agent's progress to a file at a known path as it works, so a new run can load it after a crash and ask only what is still open.
        #   Bad practice: keeping progress only in the running process: a lost connection ends every conversation, and all the findings must be found again.
        #
        #   So the coordinator loads a manifest on resume, and only the questions without an answer are asked again: Manifest(folder, code) reads manifest.json when it is there.
        # self.path is manifest.json in the exploration-state folder; when it isn't there, this is a first run with empty notes.
        if self.path.is_file():
            try:
                # Every question with its answer, every finding (also of an explorer that never finished) and the files seen come back, by KEYS.
                state = json.loads(self.path.read_text(encoding="utf-8"))
                self.questions, self.findings, self.changed, self.files_there = (state[key] for key in KEYS)
            # A file that can't be read stops the run with a clear message, rather than going on from half the notes.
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

    def drop_changed(self) -> tuple[list[str], int, int]:
        """Returns the files that have changed, and how many findings and answers no longer count."""
        # Step 7: Keep the findings true across context boundaries: drop those that rest on a changed file.
        #
        #   Overnight a developer changed orders/double.py. A finding read from yesterday's version may no longer hold, and an answer built on it would be about code that is gone.
        #
        #   Good practice: store each finding with a fingerprint of the file it came from, and drop it when the file changes, so Claude never builds on code that is gone.
        #   Bad practice: reusing yesterday's notes after the code changed: an answer built on them describes a version of orders/double.py that no longer exists.
        #
        #   So code compares each file that was read with its version today, takes out what rests on a changed file, and names that file in the notes, so an explorer reads it again: drop_changed() does it.
        # Every (file, version) that a finding rests on, or that a question's explorer opened.
        read = {(f["file"], f["version"]) for f in self.findings} | {pair for q in self.questions for pair in q["files"].items()}
        # self.code.version(file) is a fingerprint of the file's text today; a pair with another version is old.
        old = {(file, version) for file, version in read if self.code.version(file) != version}
        changed = sorted({file for file, _ in old})
        # The findings on an old version are taken out, and so are the answers whose files have changed.
        findings = [f for f in self.findings if (f["file"], f["version"]) not in old]
        answers = [q for q in self.questions if q["answer"] and old & set(q["files"].items())]
        for entry in self.questions:
            entry["answer"] = "" if entry in answers else entry["answer"]
            entry["files"] = {file: version for file, version in entry["files"].items() if (file, version) not in old}
        # self.changed puts the files in the notes as CHANGED, so the next explorer reads them; self.save() writes both files.
        gone, self.findings, self.changed = len(self.findings) - len(findings), findings, sorted({*changed, *self.changed})
        self.save()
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
