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

    def save(self, session: Session) -> None:
        # Step 1: Save the session under its name, for named session resumption: every message, and each document's version.
        #
        #   The API keeps nothing between calls, and CL-313 goes on for four days. To pick it up on Wednesday, the desk needs Monday's whole conversation, and it must know which version of each document that conversation read: without the versions, nobody could tell later that the quote it used has been replaced.
        #
        #   Good practice: save a long task's full message history together with the version of each document it read, so you can tell later which of its results have gone stale.
        #   Bad practice: saving only the messages: when a document is replaced, nothing shows that the conversation still works from its old numbers.
        #
        #   So each session is saved as one JSON text under its name, messages, versions, findings and parent together: save(session) of SavedSessions writes it.
        # json.dumps(vars(session), default=as_data) turns Claude's reply blocks into plain data, so load(name) can rebuild the session.
        self.texts[session.name] = json.dumps(vars(session), default=as_data)

    def load(self, name: str) -> Session:
        """The session as it was saved. Each call makes a new copy, so nothing done with it changes the saved one."""
        if name not in self.texts:
            raise LookupError(f"no session called {name}; there are {', '.join(self.texts) or 'none'}")
        return Session(**json.loads(self.texts[name]))

    def free_name(self, name: str) -> str:
        """This name, or one with a number behind it when there is such a session already: a new one never replaces it."""
        return next(n for n in (name, *(f"{name}-{i}" for i in range(2, len(self.texts) + 3))) if n not in self.texts)

    # Called as self.saved.fork(session.name, f"{session.name}-{way}") in sessions/long_claim.py,
    # once for each way to settle; in Claude Code: claude --resume cl-313 --fork-session.
    def fork(self, name: str, new_name: str) -> Session:
        # Step 6: Use fork_session to create parallel exploration branches: copy the session under a name of its own.
        #
        #   On Thursday afternoon Dana wants two settlements: repair the press, or replace it. Worked out one after the other in one session, the second borrows from the first: the third old version gave replacing the 30 days of the repair, $17,000 instead of $14,500. Two forks of one session both start from all it read and found, and neither sees the other.
        #
        #   Good practice: fork a session (--fork-session, or fork_session in the Agent SDK) to compare options, so each branch starts from the same work and neither sees the other.
        #   Bad practice: working out two options one after the other in one conversation: the second borrows from the first, as the third old version gave replacing the repair's 30 days.
        #
        #   So a fork is the saved session loaded again and saved under a new name, with its parent noted, while the original stays as it is: fork(name, new_name) does it, like claude --resume cl-313 --fork-session.
        # load(name) makes a new copy from the saved text, so nothing done with the fork changes the original.
        branch = self.load(name)
        # free_name(new_name) gives the fork a name that no session has yet, and parent records where it came from.
        branch.name, branch.parent = self.free_name(new_name), name
        # save(session) stores the fork as a session of its own, which can be resumed by its name.
        self.save(branch)
        return branch
