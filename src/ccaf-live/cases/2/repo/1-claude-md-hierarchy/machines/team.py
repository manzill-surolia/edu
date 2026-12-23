"""
The team's eight machines, before and after the fix.

Each person has a home folder (~) of their own and a copy of the repository. Only three home folders exist here: the
lead's before the fix, the lead's after it, and Ana's. The other six people never made a ~/.claude/CLAUDE.md.
"""

from __future__ import annotations

from pathlib import Path

from audit.memory_loader import PROJECT, Machine, Repo, clone

HOMES = Path(__file__).resolve().parent
TEAM = ("lead", "ana", "ben", "chloe", "emma", "farid", "grace", "hugo")
LEAD_BEFORE = HOMES / "lead-before" / ".claude" / "CLAUDE.md"


def before() -> list[Machine]:
    """Day 3 of the case study. Nobody has added a memory file or a rule to the repository yet."""
    repo = Repo(PROJECT, without=(".claude/", "CLAUDE.md"))
    return [Machine(name, HOMES / ("lead-before" if name == "lead" else name), repo) for name in TEAM]


def after() -> list[Machine]:
    """After the fix and a git pull: everybody has the same clone, and the lead's home folder holds only taste."""
    repo = clone(PROJECT)
    return [Machine(name, HOMES / ("lead-after" if name == "lead" else name), repo) for name in TEAM]
