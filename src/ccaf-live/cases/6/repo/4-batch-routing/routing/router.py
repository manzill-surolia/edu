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
    # Step 1: Match API approach to workflow latency requirements: batch the backlog claims, send same-day claims now.
    #
    #   A reviewer waits to start on each same-day claim, while a backlog claim feeds a next-day report that nobody reads before the following morning; a batch costs half but may take up to 24 hours, so only a claim nobody waits for can wait for one.
    #
    #   So who waits decides the path, not how urgent a claim sounds, and a group we don't know goes now: path_for(claim) returns BATCH for a backlog claim and NOW for any other.
    # Only claim.group "backlog" goes in a batch: a wrong "now" costs half a cent, a wrong "batch" can cost a reviewer the day.
    return BATCH if claim.group == "backlog" else NOW


def path_again(path: str, now: datetime, read_at: datetime) -> str:
    # Step 8: Resubmit failed batch requests alone: in a new batch while 24 hours are left before the report is read, else now.
    #
    #   In the scripted run the first batch ended at 07:50, 25.2 hours before the report is read at 09:00 the next day, so a second batch still makes it; had it ended at 16:00, a second batch could take 24 hours again and miss the report.
    #
    #   So only the requests that failed go again, never a claim that has its record, and the deadline picks the path: path_again(path, now, read_at) returns BATCH or NOW for them.
    # BATCH_LIMIT (24 hours) or more before read_at: another batch can still end in time; with less, these few go now at the full price.
    return BATCH if path == BATCH and read_at - now >= BATCH_LIMIT else NOW
