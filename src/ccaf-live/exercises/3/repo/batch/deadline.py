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


#   Good practice: use the Message Batches API, at half price, when up to 24 hours fits your deadline, and send urgent or late work through the Messages API.

#   Bad practice: sending a late retry as another batch: it can take up to 24 hours again, so the documents miss the deadline you promised.

# We define retry_route(): from the hours left before the deadline (hours_left), it picks the route for a retry, as text (-> str).
def retry_route(hours_left: float) -> str:
    # Step 5:

    # If a whole batch still fits (hours_left >= BATCH_LIMIT, 24 hours), we return "batch" at half price; otherwise "messages", the Messages API (`a if … else b` picks one).
    return "batch" if hours_left >= BATCH_LIMIT else "messages"
