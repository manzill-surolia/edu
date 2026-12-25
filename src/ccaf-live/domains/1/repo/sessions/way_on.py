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

# way_on(): chooses in code how to go on with a saved session.
#   def way_on(...)        makes a function with this name
#   session: Session       input: the saved session, with the versions it
#                          has read and its findings
#   compare: bool = False  input: True when the next question has several
#                          answers that should not influence each other
#   -> Way                 returns the choice: the way, the replaced
#                          documents, and the subjects in doubt
def way_on(session: Session, compare: bool = False) -> Way:
    # Step 2:

    # We list the documents this session knows in an older version, with replaced_since(session).
    replaced = replaced_since(session)

    # We start an empty list, for the subjects of the findings that rest on a replaced document: "damage", "repair", ...
    shaky = []

    # We go through the session's findings: each subject, and its finding (.items() gives both).
    for about, finding in session.findings.items():
        # If the finding rests on a document that was replaced, we add its subject to shaky.
        #   set(finding["documents"])  the documents the finding rests on
        #   & set(replaced)            keeps those that were replaced too
        #   if (a set)                 true when the set has anything in it
        if set(finding["documents"]) & set(replaced):
            shaky.append(about)

    # If documents were replaced, we choose between starting fresh and resuming with their names.
    if replaced:
        # Half of the findings or more counts as most; half is this desk's own rule.
        #   2 * len(shaky)            twice the findings in doubt: 2 * 4 = 8
        #   >= len(session.findings)  True: 8 is at least the 6 findings
        most = 2 * len(shaky) >= len(session.findings)

        # If most findings are in doubt, we return FRESH, as a Way with the replaced documents and the subjects in doubt: a summary is better than a history full of old numbers.
        if most:
            return Way(FRESH, replaced, shaky)

        # Only a few are in doubt, so we return NAME_CHANGES: resume, and name the replaced documents, because the rest of what it read still holds.
        return Way(NAME_CHANGES, replaced, shaky)

    # Nothing was replaced, so all that the session read still holds. If the answers must not influence each other (compare), we return FORK, with empty lists: no document, no subject.
    if compare:
        return Way(FORK, [], [])

    # Else we return RESUME, with empty lists: the session goes on, and every detail it read comes back.
    return Way(RESUME, [], [])


def in_claude_code(way: Way, name: str) -> str:
    """The same choice for a session of Claude Code that has this name."""
    names = " and ".join(way.replaced)
    return {RESUME: f"claude --resume {name}",
            NAME_CHANGES: f'claude --resume {name} "Replaced: {names}. Read the new version."',
            FRESH: f"claude -n {name}-fresh, and the summary as the first message",
            FORK: f"claude --resume {name} --fork-session"}[way.way]
