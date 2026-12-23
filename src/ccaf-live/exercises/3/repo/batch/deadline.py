"""
E3.4 · The service level agreement (SLA): how many hours are left, and which API fits in them
"""

from __future__ import annotations

SLA_HOURS = 30     # a paper that arrives now must be in the database within this time
COLLECT_HOURS = 4  # a new batch goes out this often, so a paper waits up to this long first
BATCH_LIMIT = 24   # a batch ends within 24 hours; unfinished requests expire
WORST_CASE = COLLECT_HOURS + BATCH_LIMIT
MAX_WINDOW = SLA_HOURS - BATCH_LIMIT  # collect for longer than this, and a slow batch misses the SLA


def retry_route(hours_left: float) -> str:
    # Step 5: A second batch can take 24 hours again. If less than that is left before the deadline, the failures
    # go through the Messages API. They are few, so the full price hardly matters.
    return "batch" if hours_left >= BATCH_LIMIT else "messages"
