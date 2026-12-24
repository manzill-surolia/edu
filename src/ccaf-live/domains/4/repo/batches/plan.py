"""
The plan: now or in a batch, its cost, and when a batch has to leave.

  way()    decides for one kind of work, and once more for what
           failed, when time has passed
  slack()  the sum behind both questions of time: when must a batch
           go out, and how often, if work comes in all day?
"""

from __future__ import annotations

from datetime import timedelta

from backend.workloads import Work

NOW, BATCH = "now", "batch"
BATCH_LIMIT = timedelta(hours=24)  # a batch has ended by then. Most end within an hour, but nobody promises that
REPAIR = timedelta(hours=1)  # kept free behind it: ordinary calls for what failed, and a person's look
PRICE_IN, PRICE_OUT = 4.00, 20.00  # dollars for a million tokens: Claude Opus 5.6 in December 2026
BATCH_PRICE = 0.5  # of the price, for the text that goes in and the text that comes out
GAPS = (24, 12, 8, 6, 4, 3, 2, 1)  # hours between two batches, so that they leave at the same times every day


def way(needed_in: timedelta, own_tools: bool = False) -> str:
    # Step 2: Ask when the result is needed, and send it now if that's too soon.
    #   Why: a batch can take 24 hours, and a small one isn't faster.
    #   - Needed within 24 hours plus the time for a repair: now.
    #   - Claude needs our own tools on the way: now too. Nobody runs our
    #     code inside a batch, so every turn would be a batch of its own.
    return NOW if own_tools or needed_in < BATCH_LIMIT + REPAIR else BATCH


def cost(work: Work, go: str) -> float:
    """Dollars a month for this kind of work."""
    each = (work.tokens_in * PRICE_IN + work.tokens_out * PRICE_OUT) / 1_000_000
    return work.times * each * (BATCH_PRICE if go == BATCH else 1)


def slack(needed_in: timedelta, waits: timedelta = timedelta(0)) -> timedelta:
    # Step 7: Count back from when the result is needed, with the whole 24 hours.
    #   Why: what is left is the time to repair the failed requests.
    #   - Not the usual hour: the whole 24 hours.
    #   - If work comes in all day, it also waits for the next batch:
    #     at most the time between two of them.
    return needed_in - waits - BATCH_LIMIT


def every(promise: timedelta) -> int:
    """The longest time between two batches, in hours, that keeps a promise per document. 0: no batch can keep it."""
    return next((gap for gap in GAPS if slack(promise, timedelta(hours=gap)) >= REPAIR), 0)


def hours(time: timedelta) -> str:
    """26, or 25.4"""
    return f"{time.total_seconds() / 3600:.1f}".removesuffix(".0")


def in_words(time: timedelta) -> str:
    minutes = time.total_seconds() / 60
    size, unit = (1, "minute") if minutes < 60 else (60, "hour") if minutes <= 48 * 60 else (24 * 60, "day")
    number = round(minutes / size)
    return f"{number} {unit}{'' if number == 1 else 's'}"


def for_repairs(left: timedelta) -> str:
    """What the slack of a plan means for the requests that failed."""
    if left < timedelta(0):
        return f"{hours(-left)} hours late"
    return f"{in_words(left)} for what failed" if left else "no time for what failed"
