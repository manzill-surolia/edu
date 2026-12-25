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

# fresh_from(): a new session without messages, and a summary to start it.
#   def fresh_from(...)     makes a function with this name
#   old: Session            input: the saved session, mostly out of date
#   name: str               input: the new session's name, "cl-313-fresh"
#   replaced: list[str]     input: the replaced documents' names,
#                           ["REPORT", "QUOTE", "OFFER"]
#   -> tuple[Session, str]  returns two things: the new session, and the
#                           summary as its first message
def fresh_from(old: Session, name: str, replaced: list[str]) -> tuple[Session, str]:
    # Step 4:

    # A new Session: no messages, and its own copies of what the old one read and found.
    #   Session(name, ...)           makes the session, with no messages
    #   versions=dict(old.versions)  a copy: document -> the version read
    #   findings=dict(old.findings)  a copy: subject -> its finding
    new = Session(name, versions=dict(old.versions), findings=dict(old.findings))

    # For each replaced document, has_read() notes its new version and drops the findings that rested on the old one.
    #   for document in replaced        goes through their names
    #   claim_folder.version(document)  the version in the folder now: 2
    #   new.has_read(document, ...)     notes it in the new session
    for document in replaced:
        new.has_read(document, claim_folder.version(document))

    # One line for each finding that still stands: "- age: 4 years [STATEMENT]".
    #   [f"..." for ...]             a short for loop: it makes a new list
    #   for about, f in ....items()  each pair: a subject and its finding
    #   f['says']                    what the finding says: "4 years"
    #   ', '.join(f['documents'])    the documents that it rests on
    holds = [f"- {about}: {f['says']} [{', '.join(f['documents'])}]" for about, f in new.findings.items()]

    # We start an empty list, for one line for each subject without a finding now.
    still_open = []

    # We go through SUBJECTS: each subject, and what to find out about it (.items() gives both).
    for about, what in SUBJECTS.items():
        # If the new session has no finding on it, we add a line for it: "- repair: price and days of the repair".
        if about not in new.findings:
            still_open.append(f"- {about}: {what}")

    # The replaced documents as they are in the folder now, each as plain text.
    #   claim_folder.as_text(document)  its title and lines, newest version
    #   for document in replaced        goes through their names
    texts = [claim_folder.as_text(document) for document in replaced]

    # We return the new session and its first message; an old number that is no longer true is not in it.
    #   return new, "..."          gives back both: the session, the text
    #   "\n".join([...])           puts a line break between the parts
    #   f"Claim {...}. An ..."     the first part: it names the old session
    #   ""                         makes an empty line in the message
    #   *(holds or ["- nothing"])  lays the list out item by item; the one
    #                              line "- nothing" when holds is empty
    #   *still_open, *texts        the same for the other two lists
    return new, "\n".join([
        f"Claim {claim_folder.CLAIM_ID}. An earlier session, {old.name}, has worked on it. This is a summary. Its conversation is not here.",
        "", "What it found out, and what still holds:", *(holds or ["- nothing"]),
        "", "Open now:", *still_open,
        "", "The replaced documents as they are now:", *texts,
        "", "Find out what is open and save it. The other documents have not changed. Read one of them only when you need it."])
