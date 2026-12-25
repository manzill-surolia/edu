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


# wednesday(): resumes Monday's session, and nobody says what was replaced.
#   def wednesday(...)  makes a function; just_resume() and
#                       leave_it_to_claude() below call it
#   client              the connection to the model
#   message: str        input: the next message; it names none of the
#                       three replaced documents
#   -> str              returns one text: what was read again, and which
#                       version of the quote was used
def wednesday(client, message: str) -> str:
    # We make the desk as it was: an OldDesk never compares the versions.
    desk = OldDesk(client)

    # Monday: start() lets the model read the whole folder, and saves the session as "cl-313".
    desk.start()

    # Wednesday morning: new_day() puts new versions of REPORT, QUOTE and OFFER into the folder.
    claim_folder.new_day("Wednesday")

    # We load the saved session by its name, as claude --resume cl-313 does in Claude Code.
    session = desk.saved.load(NAME)

    # We send the next message into the old conversation, and it names no document that was replaced.
    desk.run(session, message)

    # Two versions of the quote: the one this session read, and the one in the folder now.
    #   used, now = A, B               fills two names, in this order
    #   session.versions["QUOTE"]      the version this session has read: 1
    #   claim_folder.version("QUOTE")  the version in the folder now: 2
    used, now = session.versions["QUOTE"], claim_folder.version("QUOTE")

    # We return one text: what was read again, and the two versions of the quote.
    #   desk.read             the documents read in the last run: none
    #   ', '.join(desk.read)  their names as one text, ", " between them
    #   or 'nothing'          'nothing' when the text is empty, as here
    #   {used} and {now}      filled with the two versions: 1 and 2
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
