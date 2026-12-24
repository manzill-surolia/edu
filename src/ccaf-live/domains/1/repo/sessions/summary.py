"""
The summary a fresh session starts from.

It holds what still stands, what is open again, and the replaced
documents as they are now.
  - It is built from the saved findings, not by Claude retelling the chat.
  - An old number that is no longer true is left out,
    so it can't stand beside the new one.
"""

from __future__ import annotations

from backend import claim_folder
from sessions.saved_sessions import Session
from tools.folder_tools import SUBJECTS


#   Good practice: when most earlier results are out of date, start a new session from a short summary of what still holds plus the new documents, not from the old conversation.

#   Bad practice: resuming with stale tool results: old and new numbers both sit in the history, and conclusions drawn from the old ones still stand there.

def fresh_from(old: Session, name: str, replaced: list[str]) -> tuple[Session, str]:
    """A new session without messages, and the first message for it."""
    # Step 4:

    new = Session(name, versions=dict(old.versions), findings=dict(old.findings))
    # has_read(document, version) notes each new version, and drops the findings that rested on the old one.
    for document in replaced:
        new.has_read(document, claim_folder.version(document))
    # holds lists each finding that still stands, with the documents it rests on.
    holds = [f"- {about}: {f['says']} [{', '.join(f['documents'])}]" for about, f in new.findings.items()]
    # still_open lists each subject of SUBJECTS that has no finding now.
    still_open = [f"- {about}: {what}" for about, what in SUBJECTS.items() if about not in new.findings]
    # texts are the replaced documents as they are now, from claim_folder.as_text(document).
    texts = [claim_folder.as_text(document) for document in replaced]
    # The first message puts these together; an old number that is no longer true is not in it.
    return new, "\n".join([
        f"Claim {claim_folder.CLAIM_ID}. An earlier session, {old.name}, has worked on it. This is a summary. Its conversation is not here.",
        "", "What it found out, and what still holds:", *(holds or ["- nothing"]),
        "", "Open now:", *still_open,
        "", "The replaced documents as they are now:", *texts,
        "", "Find out what is open and save it. The other documents have not changed. Read one of them only when you need it."])
