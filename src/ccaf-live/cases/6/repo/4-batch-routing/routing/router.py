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


#   Good practice: use the Message Batches API only for work nobody is waiting on, and the Messages API for anything a person waits for, since a batch can take up to 24 hours.

#   Bad practice: batching every request to halve the bill: a reviewer waiting on a same-day claim may wait up to 24 hours for its result.

# We define path_for(): it decides once per claim which API it goes through, as text (-> str).
def path_for(claim: Claim) -> str:
    # Step 1:

    # A claim in the "backlog" group, which nobody waits for, goes in a BATCH; any other goes through the Messages API NOW (if ... else).
    return BATCH if claim.group == "backlog" else NOW


#   Good practice: resend only the batch requests that failed, in a new batch only while 24 hours remain before the results are needed, otherwise through the Messages API now.

#   Bad practice: resubmitting the whole batch: you pay again for requests that already worked, and a second batch sent too late can miss the deadline.

# We define path_again(): it decides the path for a request that failed, now that time has passed, as text (-> str).
def path_again(path: str, now: datetime, read_at: datetime) -> str:
    # Step 8:

    # It stays in a BATCH only if it was one and at least BATCH_LIMIT (24 hours) remain before the report is read (read_at - now); otherwise it goes NOW.
    return BATCH if path == BATCH and read_at - now >= BATCH_LIMIT else NOW
