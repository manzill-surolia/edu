"""
Works out the hours left before the 30-hour deadline (the SLA).

  - How often a new batch goes out.
  - Which API the retries use: another batch, or the Messages API.
"""

from __future__ import annotations

SLA_HOURS = 30     # a paper that arrives now must be in the database within this time
COLLECT_HOURS = 4  # a new batch goes out this often, so a paper waits up to this long first
BATCH_LIMIT = 24   # a batch ends within 24 hours; unfinished requests expire
WORST_CASE = COLLECT_HOURS + BATCH_LIMIT
MAX_WINDOW = SLA_HOURS - BATCH_LIMIT  # collect for longer than this, and a slow batch misses the SLA


def retry_route(hours_left: float) -> str:
    # Step 5: Calculate total processing time relative to SLA constraints, and send late retries through the Messages API.
    #
    #   The team promises that a paper is in the database within 30 hours: that promise is the 30-hour SLA (service level agreement). A new batch goes out every 4 hours, so a paper may wait 4 hours before it is sent, and a batch may take up to 24: 28 hours in the worst case, which leaves 2 for retries. A second batch could take 24 hours again, so when less is left, the few failures go one by one through the Messages API, at full price but in minutes.
    #
    #   Good practice: use the Message Batches API, at half price, when up to 24 hours fits your deadline, and send urgent or late work through the Messages API.
    #   Bad practice: sending a late retry as another batch: it can take up to 24 hours again, so the documents miss the deadline you promised.
    #
    #   So the hours left before the deadline choose the route of each retry round: retry_route(hours_left) returns "batch" or "messages".
    # BATCH_LIMIT (24) hours or more left: another batch fits, at half price. Less: the Messages API, through run_now() in batch/submit.py.
    return "batch" if hours_left >= BATCH_LIMIT else "messages"
