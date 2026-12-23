"""
S4.5 · The scratchpad: the plan, the findings, and a fingerprint of every file Claude has read, in NOTES.md

The agent writes it through two tools of its own, write_plan and note. A later session loads it again.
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

        # Step 2: The first plan is a best guess from the map alone. It is allowed to be wrong: it only has
        # to say where to start.
        if self.version == 1:
            self.log("[2] first plan:")

        # Step 3: Something Claude read didn't fit, so it wrote a new plan. That is the difference from a
        # fixed list of steps, which would carry on in the old order.
        if self.version > 1:
            self.log(f"[3] plan changed (version {self.version}):")

        for n, step in enumerate(self.plan, 1):
            self.log(wrapped(step, f"      {n}. ", " " * 9))
        return f"plan version {self.version} saved"

    def save(self) -> None:
        # Step 4: Write the notes to disk after every change, not at the end. If the session is compacted
        # or crashes, the file still has the plan, the findings and which version of each file was read. In
        # this demo the file is deleted with the throwaway copy; keep yours in the project's folder.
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
