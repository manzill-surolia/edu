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

    def write_plan(self, steps: list[str]) -> str:
        self.version += 1
        self.plan = [" ".join(step.split()) for step in steps]
        self.save()

        # Step 2: Save the first plan before reading any code, creating a prioritized plan from the map alone.
        #
        #   Claude has seen only the map, so its first plan is a best guess: pricing, then invoices, then labels. It may be wrong, but it only has to say where to start.
        #
        #   Good practice: ask Claude to save a first plan before it reads any code, as a best guess it will revise, so the work has a starting order you can see.
        #   Bad practice: letting Claude read code before it has any plan: it goes from file to file, and you can't see or check its order until the end.
        #
        #   So SYSTEM asks Claude to call write_plan before it reads anything, and the plan is saved as version 1: write_plan(steps).
        # self.version is 1 only for the first call of write_plan, which the program prints as the first plan.
        if self.version == 1:
            self.log("[2] first plan:")

        # Step 3: Rewrite the plan when a finding doesn't fit, so it adapts as dependencies are discovered.
        #
        #   After reading tax.py, Claude searches for RATE and finds that the nightly job changes tax.RATE and never puts it back. The map showed only that nightly imports tax, not that it changes it. A fixed list of steps would carry on in the old order.
        #
        #   Good practice: let Claude rewrite its plan through a tool when a finding doesn't fit, instead of making it follow a fixed list of steps.
        #   Bad practice: hard-coding the order of the steps: when Claude finds that the nightly job changes tax.RATE, the work still goes on in the old order.
        #
        #   So Claude calls note with the finding, then write_plan again, and the new version replaces the old one: write_plan(steps).
        # A version above 1 means the plan has changed; the new order is printed under it.
        if self.version > 1:
            self.log(f"[3] plan changed (version {self.version}):")

        for n, step in enumerate(self.plan, 1):
            self.log(wrapped(step, f"      {n}. ", " " * 9))
        return f"plan version {self.version} saved"

    def save(self) -> None:
        # Step 4: Write the notes to disk after every change: a structured summary that outlives the conversation.
        #
        #   A crash, or a conversation shortened to make room, would lose the plan and what was found. A file on disk keeps them, so a later session can pick up from there.
        #
        #   Good practice: have Claude save its plan and findings to a file after every change, because a crash or a shortened conversation loses anything kept only in its context.
        #   Bad practice: keeping the plan only in the conversation, or saving it once at the end: a crash or a compacted conversation midway loses what was learned.
        #
        #   So write_plan, note and every Read call save() at once, not at the end, and load() reads the file back: save().
        # self.ws.Write(NOTES, ...) writes NOTES.md: the plan, the findings, and each file read with its fingerprint; here it goes with the throwaway copy.
        self.ws.Write(NOTES, "\n".join(
            [f"# Plan, version {self.version}", *(f"{n}. {s}" for n, s in enumerate(self.plan, 1)),
             "# Findings", *(f"- {f}" for f in self.findings),
             "# Files read", *(f"- {name} {mark}" for name, mark in self.seen.items())]))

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
