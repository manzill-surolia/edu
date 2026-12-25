"""
A session as it is saved: the conversation, what it read and found out.

Every session is one JSON text under its name.
  - Claude Code keeps one file per session in the same way.
  - Here the texts stay in memory.
  - To keep them after the run, write them to a file or a database.
fork() is fork-based session management: it copies a saved session
under a new name, so two divergent approaches can each start from
the same shared analysis baseline and go their own ways.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass
class Session:
    name: str
    messages: list[dict] = field(default_factory=list)  # the whole history, tool results included
    versions: dict[str, int] = field(default_factory=dict)  # document -> the version this session knows
    findings: dict[str, dict] = field(default_factory=dict)  # subject -> {"says": ..., "documents": [...]}
    parent: str | None = None  # the session it was forked from

    def has_read(self, document: str, version: int) -> None:
        """Note the version. When it is a new one, the findings made from the old one are gone: they have to be made again."""
        if self.versions.get(document, version) != version:
            self.findings = {about: f for about, f in self.findings.items() if document not in f["documents"]}
        self.versions[document] = version


def as_data(block) -> dict:
    """One block of Claude's reply as plain data. to_dict() is the SDK's own way back to what the API sent, thinking included."""
    return block.to_dict(mode="json") if hasattr(block, "to_dict") else vars(block)


class SavedSessions:
    def __init__(self) -> None:
        self.texts: dict[str, str] = {}

    #   Good practice: save a long task's full message history together with the version of each document it read, so you can tell later which of its results have gone stale.

    #   Bad practice: saving only the messages: when a document is replaced, nothing shows that the conversation still works from its old numbers.

    # save(): stores a whole session as one JSON text, under its name.
    #   def save(...)     makes a function with this name
    #   self              the SavedSessions object it works on
    #   session: Session  input: the session, with its messages, the
    #                     versions it read and its findings
    #   -> None           returns nothing: the text is kept in self.texts
    def save(self, session: Session) -> None:
        # Step 1:

        # We keep the session as JSON text in self.texts, under its name.
        #   self.texts[...] = ...  stores the text under a key
        #   session.name           the key: the session's name, "cl-313"
        #   vars(session)          the session's fields, as one dict
        #   json.dumps(...)        writes that dict as JSON text
        #   default=as_data        as_data() makes plain data of what JSON
        #                          can't write: a block of a reply
        self.texts[session.name] = json.dumps(vars(session), default=as_data)

    def load(self, name: str) -> Session:
        """The session as it was saved. Each call makes a new copy, so nothing done with it changes the saved one."""
        if name not in self.texts:
            raise LookupError(f"no session called {name}; there are {', '.join(self.texts) or 'none'}")
        return Session(**json.loads(self.texts[name]))

    def free_name(self, name: str) -> str:
        """This name, or one with a number behind it when there is such a session already: a new one never replaces it."""
        return next(n for n in (name, *(f"{name}-{i}" for i in range(2, len(self.texts) + 3))) if n not in self.texts)

    #   Good practice: fork a session (--fork-session, or fork_session in the Agent SDK) to compare options, so each branch starts from the same work and neither sees the other.

    #   Bad practice: working out two options one after the other in one conversation: the second borrows from the first, as the third old version gave replacing the repair's 30 days.

    # fork(): copies a saved session under a new name, like --fork-session.
    #   def fork(...)  makes a function with this name
    #   self           the SavedSessions object it works on
    #   name: str      input: the saved session to copy, "cl-313-fresh"
    #   new_name: str  input: the copy's name, "cl-313-fresh-repair"
    #   -> Session     returns the copy; sessions/long_claim.py works out
    #                  one way to settle in each
    def fork(self, name: str, new_name: str) -> Session:
        # Step 6:

        # We load a new copy of the saved session with load(name).
        branch = self.load(name)

        # The copy gets a name of its own, and notes where it came from.
        #   ..., ... = A, B           fills two fields at once, in order
        #   branch.name               the copy's name
        #   branch.parent             the session it was forked from
        #   self.free_name(new_name)  A: new_name, with a number behind it
        #                             when a session has that name already
        #   name                      B: the name of the saved session
        branch.name, branch.parent = self.free_name(new_name), name

        # save(session) stores the fork as a session of its own, which can be resumed by its name.
        self.save(branch)

        # We return the fork.
        return branch
