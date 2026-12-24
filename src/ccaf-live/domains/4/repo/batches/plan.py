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
# The Message Batches API in numbers: a batch ends within 24 hours, at half price (BATCH_PRICE),
# and no guaranteed latency SLA. way() and slack() always count with the full 24 hours.
# Sent in batches/send.py as client.messages.batches.create(requests=[...]), one custom_id each.
BATCH_LIMIT = timedelta(hours=24)  # a batch has ended by then. Most end within an hour, but nobody promises that
REPAIR = timedelta(hours=1)  # kept free behind it: ordinary calls for what failed, and a person's look
PRICE_IN, PRICE_OUT = 4.00, 20.00  # dollars for a million tokens: Claude Opus 5.6 in December 2026
BATCH_PRICE = 0.5  # of the price, for the text that goes in and the text that comes out
GAPS = (24, 12, 8, 6, 4, 3, 2, 1)  # hours between two batches, so that they leave at the same times every day


def way(needed_in: timedelta, own_tools: bool = False) -> str:
    # Step 2: Batch only non-blocking, latency-tolerant workloads: send work now if its result is needed too soon.
    #
    #   A batch costs half, but it can take 24 hours, and a small one isn't faster. Tracing a payment is no fit either, however long it may take: the batch API does not support multi-turn tool calling within a single request, so each turn Claude takes with our tools would be a batch of its own.
    #
    #   Good practice: send work to the Batch API only when it can wait up to 24 hours and needs no tool calls along the way; send the rest as normal calls.
    #   Bad practice: batching a task where Claude calls your tools: a batch request gets one answer, so each tool turn would need a new batch and a new wait.
    #
    #   So each kind of work is asked when its result is needed and whether it needs our tools on the way: way(needed_in, own_tools) answers "now" or "batch".
    # BATCH_LIMIT + REPAIR is 25 hours: a batch may take 24, and one hour is kept for repairs; own_tools sends it now whatever the time.
    return NOW if own_tools or needed_in < BATCH_LIMIT + REPAIR else BATCH


def cost(work: Work, go: str) -> float:
    """Dollars a month for this kind of work."""
    each = (work.tokens_in * PRICE_IN + work.tokens_out * PRICE_OUT) / 1_000_000
    return work.times * each * (BATCH_PRICE if go == BATCH else 1)


def slack(needed_in: timedelta, waits: timedelta = timedelta(0)) -> timedelta:
    # Step 7: Calculate batch submission frequency based on SLA constraints, counting with the whole 24 hours.
    #
    #   An invoice that comes in just after a batch left waits for the next one, then the batch may take 24 hours. With a batch every 4 hours, 30 - 4 - 24 leaves 2 hours to repair what failed: 4-hour windows to guarantee 30-hour SLA with 24-hour batch processing.
    #
    #   Good practice: plan how often to send batches by counting back from the deadline: the wait for the next batch, plus the full 24 hours, plus time to repair failures.
    #   Bad practice: planning with the hour a batch usually takes: the API only promises 24 hours, so one slow batch breaks the deadline.
    #
    #   So the plan counts back from the promise, never with the usual hour, and every(promise) picks the longest gap that still leaves REPAIR: slack(needed_in, waits) gives the time that is left.
    # needed_in - waits - BATCH_LIMIT: the promise, less the wait for the next batch, less its full 24 hours.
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
