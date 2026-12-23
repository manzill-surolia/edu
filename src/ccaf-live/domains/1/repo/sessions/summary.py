"""
D1.7 · The summary that a fresh session starts from: what still holds, what is open again, the replaced documents as they are now

It is built from the saved findings, not by asking Claude to retell the old conversation. An old number that is no longer
true is left out, so it can't stand beside the new one.
"""

from __future__ import annotations

from backend import claim_folder
from sessions.saved_sessions import Session
from tools.folder_tools import SUBJECTS


def fresh_from(old: Session, name: str, replaced: list[str]) -> tuple[Session, str]:
    """A new session without messages, and the first message for it."""
    # Step 4: The new conversation gets no old message and no old tool result. It gets a short summary: the
    # findings that still hold, each with its documents, then what is open again, then the replaced documents as
    # they are now. It still builds on the unchanged documents, so their versions come along.
    new = Session(name, versions=dict(old.versions), findings=dict(old.findings))
    for document in replaced:
        new.has_read(document, claim_folder.version(document))
    holds = [f"- {about}: {f['says']} [{', '.join(f['documents'])}]" for about, f in new.findings.items()]
    still_open = [f"- {about}: {what}" for about, what in SUBJECTS.items() if about not in new.findings]
    texts = [claim_folder.as_text(document) for document in replaced]
    return new, "\n".join([
        f"Claim {claim_folder.CLAIM_ID}. An earlier session, {old.name}, has worked on it. This is a summary. Its conversation is not here.",
        "", "What it found out, and what still holds:", *(holds or ["- nothing"]),
        "", "Open now:", *still_open,
        "", "The replaced documents as they are now:", *texts,
        "", "Find out what is open and save it. The other documents have not changed. Read one of them only when you need it."])
