"""
The desk as it was: three versions, each with one mistake.

All three keep everything in one conversation.
Kept to compare with sessions/long_claim.py on the same claim.
  - The tests hold what each one does wrong. No real claim runs through.
just_resume and leave_it_to_claude show the importance of informing
the agent about changes to previously analyzed files when resuming.
"""

from __future__ import annotations

from backend import claim_folder, store
from sessions.long_claim import NAME, LongClaim, settle
from sessions.saved_sessions import Session
from tools.folder_tools import WAYS

RULE = "If a document has changed since you read it, read it again before you use it."


class OldDesk(LongClaim):
    """WRONG: nobody compares the versions, not even before a settlement is filed."""

    def out_of_date(self, session: Session) -> list[str]:
        return []


# Resumes Monday's session after three documents were replaced, and tells Claude nothing about it.
# Run by just_resume() and leave_it_to_claude() below, which main() in sessions/long_claim.py calls.
# In Claude Code this is claude --resume cl-313 with no word on the files that changed.
def wednesday(client, message: str) -> str:
    """Monday's session goes on after three documents were replaced. Nobody says so."""
    desk = OldDesk(client)
    desk.start()
    claim_folder.new_day("Wednesday")
    session = desk.saved.load(NAME)
    desk.run(session, message)
    used, now = session.versions["QUOTE"], claim_folder.version("QUOTE")
    return f"read again: {', '.join(desk.read) or 'nothing'}; it used version {used} of the quote, now there is version {now}"


def just_resume(client) -> str:
    return wednesday(client, settle("repair"))


def leave_it_to_claude(client) -> str:
    """WRONG: the rule asks Claude to notice something that its conversation doesn't show."""
    return wednesday(client, f"{RULE} {settle('repair')}")


def one_after_the_other(client) -> str:
    """Every document is up to date here. WRONG: the second settlement is worked out with the first one in view."""
    for day in claim_folder.NEWS:
        claim_folder.new_day(day)
    desk = OldDesk(client)
    session = desk.start()
    for way in WAYS:
        desk.run(session, settle(way))
    first, second = store.PROPOSALS[-2:]
    return f"offer: \"{claim_folder.document('OFFER')['lines'][1]}\"\n    but {second['way']} was worked out with the {second['days']} days of {first['way']}"
