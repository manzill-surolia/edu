"""
The plan: now or in a batch, its cost, and when a batch has to leave.

  way()    decides for one kind of work, and once more for what
           failed, when time has passed
  slack()  the sum behind both questions of time: when must a batch
           go out, and how often, if work comes in all day?

The Message Batches API: 50% cost savings (BATCH_PRICE), an up to
24-hour processing window (BATCH_LIMIT), and no guaranteed latency
SLA: most batches end within an hour, but nobody promises that.
"""

from __future__ import annotations

from datetime import timedelta

from backend.workloads import Work

NOW, BATCH = "now", "batch"
# BATCH_LIMIT: the Message Batches API in numbers: a processing window of up to 24 hours, half the price (BATCH_PRICE), and no guaranteed latency SLA. send.py sends a batch: messages.batches.create().
#   timedelta(...)  a length of time, to count with and to compare
#   hours=24        the full 24 hours: way() and slack() always count
#                   with them, however fast most batches are
BATCH_LIMIT = timedelta(hours=24)  # a batch has ended by then. Most end within an hour, but nobody promises that
REPAIR = timedelta(hours=1)  # kept free behind it: ordinary calls for what failed, and a person's look
PRICE_IN, PRICE_OUT = 4.00, 20.00  # dollars for a million tokens: Claude Opus 5.6 in December 2026
BATCH_PRICE = 0.5  # of the price, for the text that goes in and the text that comes out
GAPS = (24, 12, 8, 6, 4, 3, 2, 1)  # hours between two batches, so that they leave at the same times every day


#   Good practice: send work to the Batch API only when it can wait up to 24 hours and needs no tool calls along the way; send the rest as normal calls.

#   Bad practice: batching a task where the model calls your tools: a batch request gets one answer, so each tool turn would need a new batch and a new wait.

# way(): decides how one kind of work is sent: now, or in a batch.
#   def way(...)             makes a function with this name
#   needed_in: timedelta     input: the time until the result is needed
#   own_tools: bool = False  input: True when the model calls our tools
#                            on the way; False when it is left out
#   -> str                   returns a text: "now" or "batch"
def way(needed_in: timedelta, own_tools: bool = False) -> str:
    # Step 2:

    # If the work calls our own tools, or needs its result in less than 25 hours, we return NOW ("now"): a batch can't wait for our tools, and it may take 24 hours.
    #   own_tools             true when the model calls our tools on the
    #                         way: a batch request gets one answer, so
    #                         no tool of ours can run in the middle
    #   or                    one true side is enough
    #   needed_in < ...       true when the result is needed sooner than
    #   BATCH_LIMIT + REPAIR  24 hours plus 1 hour for repairs: 25 hours
    if own_tools or needed_in < BATCH_LIMIT + REPAIR:
        return NOW

    # Otherwise the work can wait for a batch at half the price, so we return BATCH ("batch").
    return BATCH


def cost(work: Work, go: str) -> float:
    """Dollars a month for this kind of work."""
    each = (work.tokens_in * PRICE_IN + work.tokens_out * PRICE_OUT) / 1_000_000
    return work.times * each * (BATCH_PRICE if go == BATCH else 1)


#   Good practice: plan how often to send batches by counting back from the deadline: the wait for the next batch, plus the full 24 hours, plus time to repair failures.

#   Bad practice: planning with the hour a batch usually takes: the API only promises 24 hours, so one slow batch breaks the deadline.

# slack(): the time left for repairs when a batch takes its full 24 hours.
#   def slack(...)        makes a function with this name
#   needed_in: timedelta  input: the time until the deadline, 30 hours
#   waits: timedelta      input: the wait for the next batch, 4 hours
#   = timedelta(0)        no wait at all when it is left out
#   -> timedelta          returns the time left: 30 - 4 - 24 = 2 hours.
#                         Below zero, a batch can't keep the deadline
def slack(needed_in: timedelta, waits: timedelta = timedelta(0)) -> timedelta:
    # Step 7:

    # We count back from the deadline (needed_in): minus the wait for the next batch (waits), minus the full BATCH_LIMIT.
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
