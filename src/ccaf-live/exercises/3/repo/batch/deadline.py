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

# retry_route(): picks the route for a retry from the hours left.
#   def retry_route(...)  makes a function with this name; process() in
#                         batch/pipeline.py and main() run it
#   hours_left: float     input: hours before the deadline, 25.1
#   -> str                returns the route: "batch" or "messages"
def retry_route(hours_left: float) -> str:
    # Step 5:

    # If a whole batch still fits (hours_left >= BATCH_LIMIT, 24 hours), we return "batch", at half price.
    if hours_left >= BATCH_LIMIT:
        return "batch"

    # The deadline is too close for another batch, so we return "messages": the Messages API answers in minutes, at full price.
    return "messages"
