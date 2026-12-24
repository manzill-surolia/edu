"""
How to go on with a saved session: resume, name changes, fresh, or fork.

Claude can't make this choice.
  - Nothing in a saved conversation shows a document changed outside it.
  - So code compares the versions, before the day's first message.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend import claim_folder
from sessions.saved_sessions import Session

RESUME, NAME_CHANGES, FRESH, FORK = "resume", "resume, and name what changed", "start fresh", "fork"


@dataclass(frozen=True)
class Way:
    way: str
    replaced: list[str]  # documents that this session knows in an older version
    shaky: list[str]  # the subjects of the findings that rest on them


def replaced_since(session: Session) -> list[str]:
    return [name for name, version in session.versions.items() if claim_folder.version(name) != version]


def way_on(session: Session, compare: bool = False) -> Way:
    """`compare`: the next question has several answers that should not influence each other."""
    # Step 2: Choose the way on by how much of the session was replaced.
    #   Why: what the session knows is only worth keeping while it holds.
    #   - Nothing: resume. A part: resume and name it. Half or more: fresh.
    #   - Then, if several ways should be compared: fork.
    replaced = replaced_since(session)
    shaky = [about for about, f in session.findings.items() if set(f["documents"]) & set(replaced)]
    if replaced:
        most = 2 * len(shaky) >= len(session.findings)  # half is this desk's own rule, not a number from the docs
        return Way(FRESH if most else NAME_CHANGES, replaced, shaky)
    return Way(FORK if compare else RESUME, [], [])


def in_claude_code(way: Way, name: str) -> str:
    """The same choice for a session of Claude Code that has this name."""
    names = " and ".join(way.replaced)
    return {RESUME: f"claude --resume {name}",
            NAME_CHANGES: f'claude --resume {name} "Replaced: {names}. Read the new version."',
            FRESH: f"claude -n {name}-fresh, and the summary as the first message",
            FORK: f"claude --resume {name} --fork-session"}[way.way]
