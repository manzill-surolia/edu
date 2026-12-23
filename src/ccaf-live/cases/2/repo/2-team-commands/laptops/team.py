"""
The team's four laptops, before and after the fix.

Each person has a home folder (~) and a copy of the repository. Only Dana and Ivy ever saved a command at home. A folder
that isn't there means: this person has nothing in ~/.claude/.
"""

from __future__ import annotations

from pathlib import Path

from checks.config_files import git_ignore
from checks.discovery import PROJECT, Laptop

HOMES = Path(__file__).resolve().parent
TEAM = ("dana", "ben", "ivy", "omar")


def before() -> list[Laptop]:
    """Dana saved review.md in ~/.claude/commands/, committed and pushed. The others pulled. Nothing in the repository
    is a command yet."""
    not_yet = (*git_ignore(PROJECT), "/.claude/commands/", "/.claude/skills/")
    return [Laptop(person, HOMES / person, left_out=not_yet) for person in TEAM]


def after(dana_keeps_her_copy: bool = False) -> list[Laptop]:
    """The files are in the repository's .claude/, and everybody pulled. Dana moved her file, so her home folder has no
    review.md any more. Or she copied it and kept the old one."""
    homes = {person: HOMES / person for person in TEAM}
    if not dana_keeps_her_copy:
        homes["dana"] = HOMES / "dana-after-the-move"  # no such folder: her ~/.claude/ is empty now
    return [Laptop(person, homes[person], left_out=git_ignore(PROJECT)) for person in TEAM]
