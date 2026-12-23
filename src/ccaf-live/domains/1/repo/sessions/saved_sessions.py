"""
D1.7 · A session as it is saved: the conversation, what it has read, what it has found out

Every session is one JSON text under its name, as Claude Code keeps one file per session. Here the texts stay in memory. To
keep them after the program has ended, write them to a file or a database: the rest stays the same.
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
        # Step 1: The API keeps nothing, so a conversation that has to last until tomorrow is saved here: every
        # message, and beside them the version of each document. Without the versions nobody could tell later
        # what has gone out of date.
        self.texts[session.name] = json.dumps(vars(session), default=as_data)

    def load(self, name: str) -> Session:
        """The session as it was saved. Each call makes a new copy, so nothing done with it changes the saved one."""
        if name not in self.texts:
            raise LookupError(f"no session called {name}; there are {', '.join(self.texts) or 'none'}")
        return Session(**json.loads(self.texts[name]))

    def free_name(self, name: str) -> str:
        """This name, or one with a number behind it when there is such a session already: a new one never replaces it."""
        return next(n for n in (name, *(f"{name}-{i}" for i in range(2, len(self.texts) + 3))) if n not in self.texts)

    def fork(self, name: str, new_name: str) -> Session:
        # Step 6: A fork is a copy under a name of its own. It starts with everything the first session has read
        # and found, and goes its own way from there. The first session stays as it is and can be forked again.
        branch = self.load(name)
        branch.name, branch.parent = self.free_name(new_name), name
        self.save(branch)
        return branch
