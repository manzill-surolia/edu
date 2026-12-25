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


# path_for(): decides once per claim which API it goes through.
#   def path_for(...)  makes a function with this name; run_day() and
#                      main() in routing/day.py and the tests call it
#   claim: Claim       input: one claim, such as CLM-4101 of the
#                      "backlog" group
#   -> str             returns the path: BATCH or NOW
def path_for(claim: Claim) -> str:
    # Step 1:

    # If the claim is in the "backlog" group, nobody waits for it, so it goes in a BATCH, at half price.
    if claim.group == "backlog":
        return BATCH

    # Any other claim has a reviewer waiting, so we send it through the Messages API NOW.
    return NOW


# path_again(): decides the path for a request that failed, now that time has passed.
#   def path_again(...)  makes a function with this name; process() in
#                        routing/day.py and the tests call it
#   path: str            input: the path it took, such as BATCH
#   now: datetime        input: the time now, such as 07:50
#   read_at: datetime    input: when the report is read: 09:00 the next
#                        day
#   -> str               returns the path for the next try: BATCH or NOW
def path_again(path: str, now: datetime, read_at: datetime) -> str:
    # Step 8:

    # If it went NOW, a reviewer waits for it, so it goes NOW again, however much time is left.
    if path != BATCH:
        return NOW

    # We work out the time left before the report is read (subtracting two datetimes gives a timedelta).
    time_left = read_at - now

    # If less than BATCH_LIMIT (24 hours) is left, a second batch could miss the report, since a batch can take that long, so we send the request NOW.
    if time_left < BATCH_LIMIT:
        return NOW

    # If enough time is left, we keep it in a BATCH, at half price.
    return BATCH
