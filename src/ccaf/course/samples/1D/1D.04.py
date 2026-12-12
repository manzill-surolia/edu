"""1D.04 · Retry Logic — When to Retry, When to Abort

Problem: API calls fail, and one retry rule for every failure goes wrong both
ways. Retrying a persistent error (400, 401, 403, 404) just fails again, while
retrying an overload at once, in step with every other client that failed at the
same moment, hits the server again when it can least cope. A retry loop with no
limit never gives up, and the SDK's own retries stacked on top multiply the
attempts.

Solution: Sort every error first. Transient errors (429, 5xx, 529 overloaded,
network) are retried with full-jitter exponential backoff inside a retry budget
of attempts and seconds, honouring retry-after. Persistent errors (400, 401, 403,
404 and other 4xx) abort at once: the same request fails again. The SDK's own
retries are switched off so this code owns the policy. An offline demo shows the
policy first; a live call follows if a key is set.

Flow:
  Each attempt: call the function -> transient error? -> budget left? -> back off and retry ↺
  Persistent:   400, 401, 403, 404, other 4xx -> abort at once
  Wait time:    retry-after header? -> else full jitter, capped at 30s
  Demo:         offline flaky call + bad request -> live call if a key is set

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: logging narrates each attempt, random adds jitter, time sleeps.
import logging
import os  # to check for an API key before the live call
import random
import time
from dataclasses import dataclass, field  # the retry budget is a small dataclass
from typing import Callable, TypeVar  # with_retry wraps any zero-argument function

# The Anthropic SDK, plus its HTTP library to build realistic errors for the demo.
import anthropic
import httpx2  # installed with anthropic; used only to build errors for the demo

# The model for the live call.
MODEL = "claude-opus-5-5"
# The SDK retries 408/409/429/5xx twice by default. Here the code owns the retry
# policy, so switch the SDK's off: two stacked retry loops multiply the attempts.
client = anthropic.Anthropic(max_retries=0)

# Every attempt is logged, so the run shows why it retried or gave up.
logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("retry")
T = TypeVar("T")  # whatever the wrapped function returns

# Server-side status codes worth retrying (529 means overloaded).
TRANSIENT_STATUS = {500, 502, 503, 504, 529}
# Step 5: PERSISTENT errors. The same request will fail the same way, so never retry.
PERSISTENT = (  # 400 bad request, 401 bad key, 403 forbidden, 404 e.g. wrong model id
    anthropic.BadRequestError, anthropic.AuthenticationError,
    anthropic.PermissionDeniedError, anthropic.NotFoundError,
)


# Steps 2 and 5: decides whether an error is worth another try.
def is_transient(exc: Exception) -> bool:
    """TRANSIENT: may work if we wait. PERSISTENT: retrying cannot fix it."""
    if isinstance(exc, PERSISTENT):  # 400, 401, 403, 404
        return False
    if isinstance(exc, anthropic.RateLimitError):  # 429
        return True
    if isinstance(exc, anthropic.APIStatusError):
        return exc.status_code in TRANSIENT_STATUS  # any other 4xx is persistent
    return isinstance(exc, anthropic.APIConnectionError)  # includes APITimeoutError


# Step 3: the budget. Retries stop when either the attempts or the time run out.
@dataclass
class RetryBudget:
    """RETRY BUDGET: give up when either the attempts or the time run out."""
    max_attempts: int = 5  # at most 5 calls in all
    max_total_seconds: float = 60.0  # including the waits between them
    attempts: int = 0  # calls made so far
    started: float = field(default_factory=time.monotonic)  # when the first one began

    # True if one more attempt, after waiting `delay` seconds, stays inside both limits.
    def allows(self, delay: float) -> bool:
        elapsed = time.monotonic() - self.started  # time spent so far
        return (self.attempts < self.max_attempts  # attempts left
                and elapsed + delay <= self.max_total_seconds)  # time left after the wait


# Steps 7-8: how long to wait before the next attempt.
def backoff(attempt: int, exc: Exception, base: float, cap: float = 30.0) -> float:
    # Step 7: a 429 or 529 may say how long to wait, in its retry-after header.
    if isinstance(exc, anthropic.APIStatusError):
        retry_after = exc.response.headers.get("retry-after", "")  # seconds, as text
        if retry_after.isdigit():
            return float(retry_after)  # the server knows best; honour it
    # Step 8 (FULL JITTER): a random wait up to the exponential ceiling, so clients
    # that failed together do not all retry at the same moment.
    return random.uniform(0, min(cap, base * 2**attempt))


# The retry loop: run fn, and on an error either abort, give up, or wait and try again.
def with_retry(fn: Callable[[], T], budget: RetryBudget, base: float = 1.0) -> T:
    while True:  # ↺ back to step 1 after each wait
        budget.attempts += 1  # every attempt counts against the budget
        n = budget.attempts
        try:
            result = fn()  # Step 1: call the function
        except Exception as exc:  # sorted into transient or persistent below
            name = type(exc).__name__  # for the log line
            # Step 2: is this error worth another try?
            if not is_transient(exc):
                log.error("attempt %d: %s is persistent, abort", n, name)
                raise  # Step 6: abort at once; the same request would fail again
            # Step 3: work out the wait, and give up if the budget can't cover it.
            delay = backoff(n - 1, exc, base)
            if not budget.allows(delay):
                log.error("attempt %d: %s, retry budget spent, give up", n, name)
                raise  # out of attempts or time: the caller gets the error
            # Step 4: back off, then loop round for another attempt.
            log.warning("attempt %d: %s is transient, retry in %.2fs", n, name, delay)
            time.sleep(delay)
        else:
            # Success: log it and hand the result back.
            log.info("attempt %d: ok", n)
            return result


# For step 10's live call: messages.create wrapped in the retry loop, with a fresh budget.
def call_with_retry(**kwargs) -> anthropic.types.Message:
    return with_retry(lambda: client.messages.create(**kwargs), RetryBudget())


# The demo needs real SDK errors without a real outage, so it builds them by hand.
def fake_error(cls: type, status: int, retry_after: str = "") -> Exception:
    """Build the SDK error a real response with this status would raise."""
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    headers = {"retry-after": retry_after} if retry_after else {}  # an optional hint
    response = httpx2.Response(status, headers=headers, request=request)
    return cls(f"HTTP {status}", response=response, body=None)


# Step 9: the policy on fake errors. No key, no network, and the waits are short.
def offline_demo() -> None:
    # Two transient failures in a row: overloaded, then rate limited with retry-after.
    errors = [fake_error(anthropic.APIStatusError, 529),  # overloaded
              fake_error(anthropic.RateLimitError, 429, retry_after="1")]

    def flaky() -> str:  # fails twice with transient errors, then succeeds
        if errors:
            raise errors.pop(0)  # the next queued error
        return "SKU-7: 0 on hand, restock 2026-10-14"

    def bad_request() -> str:  # a persistent error: retrying would not help
        raise fake_error(anthropic.BadRequestError, 400)

    # The flaky call succeeds on its third attempt; the bad request aborts on its first.
    print("Flaky call:", with_retry(flaky, RetryBudget(), base=0.5))
    try:
        with_retry(bad_request, RetryBudget(), base=0.5)  # raises at once
    except anthropic.BadRequestError as exc:  # step 6 re-raised it
        print("Persistent error: aborted after one attempt:", exc)


# Run the offline demo, then one live call through the same policy if a key is set.
if __name__ == "__main__":
    offline_demo()  # Step 9
    # Step 10: the live call needs a key; without one, stop after the demo.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Set ANTHROPIC_API_KEY to make the live call.")
        raise SystemExit
    # A real call, retried by the same policy if it hits a transient error.
    question = "In one sentence: why must a refund bot never blindly retry a refund?"
    response = call_with_retry(
        model=MODEL, max_tokens=4000, output_config={"effort": "low"},  # a short answer
        messages=[{"role": "user", "content": question}],
    )
    # Print the text, or the stop reason if the reply didn't finish normally.
    text = "".join(b.text for b in response.content if b.type == "text")
    print(text if response.stop_reason == "end_turn" else response.stop_reason)
