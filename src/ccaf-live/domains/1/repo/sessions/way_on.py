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


#   Good practice: before you resume a session, check in code which documents changed since it was saved: resume if little changed, start fresh from a summary if most did.

#   Bad practice: deciding by habit, always resume or always restart: you either keep stale results the model can't spot, or throw away work that still holds.

# We define way_on(): it chooses in code how to go on with a saved session (-> Way); `compare` means the next question has several answers that should not influence each other.
def way_on(session: Session, compare: bool = False) -> Way:
    # Step 2:

    # We list the documents this session knows in an older version, with replaced_since(session).
    replaced = replaced_since(session)

    # We keep the subjects of the findings that rest on a replaced document (`&` keeps what two sets share).
    shaky = [about for about, f in session.findings.items() if set(f["documents"]) & set(replaced)]

    # If documents were replaced, we choose between starting fresh and resuming with their names.
    if replaced:
        # Half of the findings or more counts as most; half is this desk's own rule.
        most = 2 * len(shaky) >= len(session.findings)

        # We return FRESH when most findings are shaky, else NAME_CHANGES (`if ... else`), with the replaced documents and the shaky subjects.
        return Way(FRESH if most else NAME_CHANGES, replaced, shaky)

    # Nothing was replaced, so we return RESUME, or FORK when the next question has answers that should not influence each other.
    return Way(FORK if compare else RESUME, [], [])


def in_claude_code(way: Way, name: str) -> str:
    """The same choice for a session of Claude Code that has this name."""
    names = " and ".join(way.replaced)
    return {RESUME: f"claude --resume {name}",
            NAME_CHANGES: f'claude --resume {name} "Replaced: {names}. Read the new version."',
            FRESH: f"claude -n {name}-fresh, and the summary as the first message",
            FORK: f"claude --resume {name} --fork-session"}[way.way]
