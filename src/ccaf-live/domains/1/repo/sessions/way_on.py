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
    # Step 2: Choose between session resumption and starting fresh with injected summaries, by how much was replaced.
    #
    #   Resuming keeps all that the session read and worked out, which is right while the prior context is mostly valid. On Wednesday the report, the quote and the offer were replaced, and 4 of 6 findings rest on them: when prior tool results are stale, the conversation holds two versions of nearly everything. Claude can't see the change itself.
    #
    #   Good practice: before you resume a session, check in code which documents changed since it was saved: resume if little changed, start fresh from a summary if most did.
    #   Bad practice: deciding by habit, always resume or always restart: you either keep stale results Claude can't spot, or throw away work that still holds.
    #
    #   So code compares the versions before the day's first message: nothing replaced, resume; a part, resume and name it; half of the findings or more, start fresh; ways to compare, fork. way_on(session, compare) decides.
    # replaced_since(session) lists the documents whose version in the folder is newer than the one this session read.
    replaced = replaced_since(session)
    # shaky holds the subjects of the findings that rest on a replaced document.
    shaky = [about for about, f in session.findings.items() if set(f["documents"]) & set(replaced)]
    if replaced:
        # Half of the findings or more means start fresh, fewer means resume and name it; half is this desk's own rule.
        most = 2 * len(shaky) >= len(session.findings)
        return Way(FRESH if most else NAME_CHANGES, replaced, shaky)
    # Nothing replaced: resume, or fork when the next question has answers that should not influence each other.
    return Way(FORK if compare else RESUME, [], [])


def in_claude_code(way: Way, name: str) -> str:
    """The same choice for a session of Claude Code that has this name."""
    names = " and ".join(way.replaced)
    return {RESUME: f"claude --resume {name}",
            NAME_CHANGES: f'claude --resume {name} "Replaced: {names}. Read the new version."',
            FRESH: f"claude -n {name}-fresh, and the summary as the first message",
            FORK: f"claude --resume {name} --fork-session"}[way.way]
