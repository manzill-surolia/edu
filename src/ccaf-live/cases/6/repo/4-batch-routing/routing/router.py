"""
The path a claim takes: does a person wait for it?

  path_for()    decides once per claim
  path_again()  decides for the requests that failed, when time has
                passed
"""

from __future__ import annotations

from datetime import datetime, timedelta

from claims.reader import Claim

NOW, BATCH = "Messages API, now", "Message Batches API"
BATCH_LIMIT = timedelta(hours=24)  # a batch has ended by then, one way or the other. Nothing sooner is promised
UNTIL_READ = timedelta(hours=26)  # the batch goes out at 07:00, and the report is read at 09:00 the next day


def path_for(claim: Claim) -> str:
    # Step 1: Batch only a claim that nobody waits for; send the rest now.
    #   Why: who waits decides, not how urgent the claim sounds.
    #   - A group we don't know goes now.
    #   - A wrong "now" costs half a cent; a wrong "batch" can cost a
    #     reviewer the day.
    return BATCH if claim.group == "backlog" else NOW


def path_again(path: str, now: datetime, read_at: datetime) -> str:
    # Step 8: Retry the failures in a batch only if 24 hours are left.
    #   Why: a second batch may take 24 hours again, past the report.
    #   - Only the failures go: a claim with its record would be paid twice.
    #   - If less is left, these few go now, at the full price.
    return BATCH if path == BATCH and read_at - now >= BATCH_LIMIT else NOW
