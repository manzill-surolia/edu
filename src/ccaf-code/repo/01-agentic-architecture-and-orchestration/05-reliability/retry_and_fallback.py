"""
Retries transient failures with backoff, then falls back explicitly.

  - Only 429, 5xx, 529 and timeouts are retried, within a budget.
  - Backoff is exponential with jitter, and honours retry-after.
  - 400, 401, 403 and 404 stop at once; the fallback chain is logged.

Run:
  python 05-reliability/retry_and_fallback.py     offline; simulated
                                                  flaky calls, no
                                                  real sleeping
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable

TRANSIENT = {429, 500, 502, 503, 504, 529}


class CallError(Exception):
    def __init__(self, status: int, retry_after: float | None = None):
        super().__init__(f"HTTP {status}")
        self.status = status
        self.retry_after = retry_after


@dataclass
class RetryBudget:
    max_attempts: int = 4
    max_total_wait: float = 30.0
    base: float = 0.5
    cap: float = 8.0


def backoff(attempt: int, budget: RetryBudget, retry_after: float | None) -> float:
    """
    Wait time before the next attempt.
    - retry-after from the server wins: it knows when capacity returns.
    - otherwise "full jitter": random between 0 and min(cap, base * 2^attempt).
    """
    if retry_after is not None:
        return retry_after
    return random.uniform(0, min(budget.cap, budget.base * 2 ** attempt))


def with_retry(fn: Callable[[], str], budget: RetryBudget, sleep=lambda s: None) -> str:
    """
    Retry loop that owns the policy. In production pass time.sleep for sleep,
    and create the client with anthropic.Anthropic(max_retries=0) so the SDK
    does not retry underneath you.
    """
    waited = 0.0
    for attempt in range(budget.max_attempts):
        try:
            return fn()
        except CallError as err:
            if err.status not in TRANSIENT:
                raise                                    # persistent: abort now
            delay = backoff(attempt, budget, err.retry_after)
            if attempt + 1 == budget.max_attempts or waited + delay > budget.max_total_wait:
                raise                                    # budget spent: let the fallback chain handle it
            print(f"    attempt {attempt + 1}: HTTP {err.status}, waiting {delay:.2f}s")
            waited += delay
            sleep(delay)
    raise RuntimeError("unreachable")


def with_fallbacks(chain: list[tuple[str, Callable[[], str]]], budget: RetryBudget) -> str:
    """
    Ordered fallback chain: primary model -> secondary model -> cached answer.
    Each option gets its own retry budget; each switch is logged so degraded
    answers are visible in monitoring.
    """
    for name, fn in chain:
        try:
            print(f"  trying {name}")
            return with_retry(fn, budget)
        except CallError as err:
            print(f"  {name} failed with HTTP {err.status}; falling back")
    return "Sorry, the service is busy. Your request has been queued for a human."


def flaky(statuses: list[int], answer: str) -> Callable[[], str]:
    """Simulated API call that fails with the given statuses, then succeeds."""
    seq = iter(statuses)

    def call() -> str:
        status = next(seq, None)
        if status is not None:
            raise CallError(status)
        return answer
    return call


if __name__ == "__main__":
    random.seed(1)
    budget = RetryBudget()
    print("case 1: transient overload, recovers on retry")
    print("  ->", with_fallbacks([("claude-opus-5-6", flaky([529, 529], "primary answer"))], budget))

    print("case 2: primary keeps failing, secondary model serves")
    print("  ->", with_fallbacks([
        ("claude-opus-5-6", flaky([503] * 10, "never")),
        ("claude-sonnet-5-6", flaky([], "secondary answer")),
    ], budget))

    print("case 3: 400 bad request is never retried, falls straight through")
    print("  ->", with_fallbacks([("claude-opus-5-6", flaky([400], "never")), ("cache", flaky([], "cached answer"))], budget))
