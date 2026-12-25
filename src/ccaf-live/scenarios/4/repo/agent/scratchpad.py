"""
The scratchpad in NOTES.md: the plan, the findings, the files read.

Each file Claude reads is kept with a fingerprint of its contents.
  - The agent writes it through two tools of its own, write_plan and note.
  - A later session loads it again.
"""

from __future__ import annotations

import hashlib

from agent.coding_tools import DEFINITIONS, STR, CodingTools, schema
from agent.console import quiet, wrapped

NOTES = "NOTES.md"
STEPS = {"type": "array", "items": {"type": "string", "description": "file: what to test and why"}}
READ_ONLY = [DEFINITIONS["Read"], DEFINITIONS["Grep"]]
TOOLS = [*READ_ONLY,
         schema("write_plan", "Save the test plan, most important first. Replaces the earlier plan.",
                {"steps": STEPS}),
         schema("note", "Save one finding that matters later: the file, the fact, and why it matters.",
                {"finding": STR})]


class Scratchpad:
    """What one session knows. Everything in it is also on disk."""

    def __init__(self, ws: CodingTools, log=quiet):
        self.ws, self.log = ws, log
        self.version, self.plan, self.findings, self.seen = 0, [], [], {}

    # write_plan(): the function behind the write_plan tool: it saves a new plan.
    #   def write_plan(...)  makes a method with this name; the loop runs it
    #                        when the model asks for write_plan
    #   self                 the Scratchpad of this session
    #   steps: list[str]     input: the plan, most important first:
    #                        ["shop/pricing.py: every price starts here"]
    #   -> str               returns a short confirmation for the model:
    #                        "plan version 1 saved"
    def write_plan(self, steps: list[str]) -> str:
        # We add 1 to self.version, so each new plan gets the next version number.
        self.version += 1

        # split() and " ".join put each step on one line with single spaces, so load() can read it back (the brackets are a short for loop).
        #   step.split()        the step's words, without line breaks
        #   " ".join(...)       the words again, one space between them
        #   [... for step ...]  one such line for each step, in order
        self.plan = [" ".join(step.split()) for step in steps]

        # self.save() writes the plan to NOTES.md right away.
        self.save()

        #   Good practice: ask the model to save a first plan before it reads any code, as a best guess it will revise, so the work has a starting order you can see.

        #   Bad practice: letting the model read code before it has any plan: it goes from file to file, and you can't see or check its order until the end.

        # Step 2:

        # If this is version 1, the model's first plan, we log it under the heading "first plan:".
        if self.version == 1:
            self.log("[2] first plan:")

        #   Good practice: let the model rewrite its plan through a tool when a finding doesn't fit, instead of making it follow a fixed list of steps.

        #   Bad practice: hard-coding the order of the steps: when the model finds that the nightly job changes tax.RATE, the work still goes on in the old order.

        # Step 3:

        # If the version is higher than 1, the model rewrote its plan, so we log that it changed and its version.
        if self.version > 1:
            self.log(f"[3] plan changed (version {self.version}):")

        # We log each step with its number from 1 (enumerate), wrapped by wrapped() to fit a narrow terminal.
        #   f"       {n}. "  what goes before the first line: "      1. "
        #   " " * 9  what goes before the next lines: 9 spaces
        for n, step in enumerate(self.plan, 1):
            self.log(wrapped(step, f"      {n}. ", " " * 9))

        # We tell the model which version was saved.
        return f"plan version {self.version} saved"

    #   Good practice: have the model save its plan and findings to a file after every change, because a crash or a shortened conversation loses anything kept only in its context.

    #   Bad practice: keeping the plan only in the conversation, or saving it once at the end: a crash or a compacted conversation midway loses what was learned.

    # save(): writes the plan, the findings and the files read to NOTES.md.
    #   def save(...)  makes a method with this name; write_plan(), note()
    #                  and read() run it after every change
    #   self           the Scratchpad of this session
    #   -> None        returns nothing: it writes NOTES.md in the copy
    def save(self) -> None:
        # Step 4:

        # NOTES.md starts with the plan's heading and its version: "# Plan, version 2".
        notes_lines = [f"# Plan, version {self.version}"]

        # We go through the plan's steps, numbered from 1 by enumerate(self.plan, 1).
        for n, step in enumerate(self.plan, 1):
            # We add each step as a numbered line: "1. shop/pricing.py: every price starts here".
            notes_lines.append(f"{n}. {step}")

        # We add the heading of the findings.
        notes_lines.append("# Findings")

        # We go through the findings in the order they were noted.
        for finding in self.findings:
            # We add each finding as a line that starts with "- ".
            notes_lines.append(f"- {finding}")

        # We add the heading of the files read.
        notes_lines.append("# Files read")

        # We go through the files read, each with its fingerprint (self.seen.items()).
        for name, mark in self.seen.items():
            # We add each file and its fingerprint: "- shop/pricing.py 8a5282f5".
            notes_lines.append(f"- {name} {mark}")

        # We put the lines one under another ("\n".join).
        notes_text = "\n".join(notes_lines)

        # self.ws.Write() replaces NOTES.md in the copy with that text, so the notes survive a crash or a shortened conversation.
        self.ws.Write(NOTES, notes_text)

    def note(self, finding: str) -> str:
        self.findings.append(" ".join(finding.split()))  # one line each, so load() can read it back
        self.save()
        self.log(wrapped(self.findings[-1], "      noted: ", " " * 13))
        return "noted"

    def read(self, file_path: str) -> str:
        output, file_path = self.ws.Read(file_path), self.ws.name_of(file_path)
        self.seen[file_path] = self.fingerprint(file_path)
        self.save()
        self.log(f"      read {file_path}")
        return output

    def grep(self, **args) -> str:
        self.log(f"      searched for {args.get('pattern')}")
        return self.ws.Grep(**args)

    def functions(self) -> dict:
        """The functions behind TOOLS."""
        return {"Read": self.read, "Grep": self.grep, "write_plan": self.write_plan, "note": self.note}

    def fingerprint(self, name: str) -> str:
        return hashlib.sha256(self.ws.text(name).encode()).hexdigest()[:8]

    def changed(self) -> list[str]:
        """Files that are different now, or gone, since Claude read them."""
        now = self.ws.files()
        return [name for name, mark in self.seen.items() if name not in now or self.fingerprint(name) != mark]

    def load(self) -> Scratchpad:
        """Take over what an earlier session left in NOTES.md, if it left anything."""
        if NOTES not in self.ws.files():
            return self
        plan, _, rest = self.ws.text(NOTES).partition("\n# Findings")
        findings, _, seen = rest.partition("\n# Files read")
        self.version = int(plan.splitlines()[0].rsplit(" ", 1)[1])
        self.plan = [line.split(". ", 1)[1] for line in plan.splitlines()[1:]]
        self.findings = [line[2:] for line in findings.splitlines() if line]
        self.seen = dict(line[2:].rsplit(" ", 1) for line in seen.splitlines() if line)
        return self
