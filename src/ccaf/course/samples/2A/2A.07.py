"""2A.07 · Tool Retry Logic and Partial Success Patterns

Problem: A refund tool sits in front of a flaky payments service that rate-limits,
times out and rejects bad cards. Retrying blindly can pay a customer twice when
a timeout hid a payment that went through, retrying a bad card never helps, a
batch that is all-or-nothing hides the refunds that worked, and during an outage
every call keeps hitting the service.

Solution: A refund tool in front of a flaky fake payments service. Error codes
sort failures: transient ones are retried with backoff and jitter, permanent ones
never are. An idempotency key makes a retry safe even if the first attempt paid
out. A batch of five refunds returns a partial success, and a circuit breaker
guards an outage.

Flow:
  Each refund: idempotency key -> call through the breaker -> receipt or error code
  Retry:       transient only -> backoff with jitter -> same key, no double pay ↺
  Batch:       refunded + failed lists -> partial_success status
  Outage:      4 transient failures in a row -> breaker opens -> fail fast

Run: python 2A.07.py (offline, standard library only).
"""

# Standard library: json prints rows, random fakes the flaky service, and time
# gives the backoff sleeps and the breaker's clock.
import json
import random
import time
from typing import Callable  # the type of the calls that retry and the breaker wrap

SEED = 99  # seeded randomness: every run prints the same thing
# ERROR CODES -> category. The category, not the code, decides what happens next.
CATEGORY = {"TIMEOUT": "transient", "RATE_LIMITED": "transient",  # worth a retry
            "INVALID_CARD": "permanent", "ORDER_NOT_FOUND": "permanent",  # never retry
            "CIRCUIT_OPEN": "unavailable"}  # the breaker refused the call
# The batch: five refunds (order id -> amount). A-1003's card is bad.
REFUNDS = {"A-1001": 59.0, "A-1002": 24.5, "A-1003": 12.0, "A-1004": 80.0,
           "A-1005": 15.0}
BAD_CARDS = {"A-1003"}  # always fails with INVALID_CARD, a permanent error
JITTER = random.Random(SEED)  # its own seeded generator for the backoff jitter


# A failed payment call: its code, the code's category, and how many attempts
# were made before giving up (with_retry updates that).
class PaymentError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code, self.category, self.attempts = code, CATEGORY[code], 1  # 1 until retried


# A fake payments service that fails like a real one: rate limits, timeouts
# before paying, and timeouts after paying (the dangerous kind).
class FlakyPayments:
    # fail_rate sets how often a call fails; down=True simulates a full outage.
    def __init__(self, rng: random.Random, fail_rate: float = 0.5, down: bool = False):
        self.rng, self.fail_rate, self.down = rng, fail_rate, down
        self.ledger: dict[str, dict] = {}  # idempotency key -> receipt
        self.calls = self.replays = 0  # attempts that arrived / replays from the ledger

    # Step 3: one refund attempt. Returns a receipt or raises a PaymentError code.
    def refund(self, order_id: str, amount: float, key: str) -> dict:
        self.calls += 1  # every attempt that reaches the service
        if self.down:
            raise PaymentError("TIMEOUT")  # outage: every call times out
        # Step 6 (IDEMPOTENT): same key, same receipt, no new payout.
        if key in self.ledger:
            self.replays += 1
            return self.ledger[key]
        # A bad card fails every time, so retrying it is pointless (permanent).
        if order_id in BAD_CARDS:
            raise PaymentError("INVALID_CARD")
        # Otherwise roll the dice: rate limited, timed out, or paid.
        roll = self.rng.random()
        if roll < self.fail_rate / 2:
            raise PaymentError("RATE_LIMITED")  # transient: try again later
        if roll < self.fail_rate * 3 / 4:
            raise PaymentError("TIMEOUT")  # failed before paying
        # The payment goes through and is recorded under its key...
        receipt = {"order_id": order_id, "amount": amount, "ref": f"rf_{self.calls}"}
        self.ledger[key] = receipt
        # ...but sometimes the reply is lost, so the caller sees a timeout anyway.
        if roll < self.fail_rate:
            raise PaymentError("TIMEOUT")  # paid, but the reply was lost
        return receipt


# Steps 9-11: a circuit breaker in front of the service, so an outage fails fast
# instead of every refund waiting through its own retries.
class CircuitBreaker:
    """Opens after `threshold` transient failures in a row; fails fast while open."""

    # threshold: transient failures in a row before opening; cooldown: seconds open.
    def __init__(self, threshold: int = 4, cooldown: float = 30.0):
        self.threshold, self.cooldown = threshold, cooldown
        self.failures, self.opened_at = 0, None  # closed: no failures, never opened

    # Calls fn through the breaker and counts its transient failures.
    def call(self, fn: Callable[..., dict], *args) -> dict:
        # While open, refuse at once until the cooldown has passed.
        if self.opened_at is not None:
            if time.monotonic() - self.opened_at < self.cooldown:
                raise PaymentError("CIRCUIT_OPEN")  # Step 11: fail fast
            self.opened_at = None  # HALF-OPEN: let one call through to test
        try:
            result = fn(*args)  # the real call to the service
        except PaymentError as e:
            if e.category == "transient":  # a bad card says nothing about health
                self.failures += 1  # Step 9: one more transient failure in a row
                if self.failures >= self.threshold:
                    self.opened_at = time.monotonic()  # Step 10: the breaker opens
            raise  # the caller still sees the error
        self.failures = 0  # a success ends the streak
        return result


# Retries fn on transient errors only, with exponential backoff and jitter.
# Returns the result and the attempt it succeeded on.
def with_retry(fn: Callable[..., dict], *args, attempts: int = 3,
               base: float = 0.001) -> tuple[dict, int]:
    for attempt in range(1, attempts + 1):  # attempts 1, 2, 3
        try:
            return fn(*args), attempt  # the same args each time, so the same key
        except PaymentError as e:
            e.attempts = attempt  # how far it got, for the failed list
            # Step 4: only transient errors are retried.
            if e.category != "transient" or attempt == attempts:
                raise  # PERMANENT, breaker open, or out of attempts: stop here
            # Step 5 (BACKOFF + JITTER): wait longer each time, by a random amount.
            time.sleep(JITTER.uniform(0, base * 2 ** attempt))


# Refunds the whole batch, one order at a time, and reports a partial success
# instead of all-or-nothing.
def batch_refund(service: FlakyPayments, breaker: CircuitBreaker) -> dict:
    ok, failed = [], []  # receipts, and failures with what to do about them
    for order_id, amount in REFUNDS.items():
        key = f"refund:{order_id}:{amount}"  # Step 1: stable per operation, not per attempt
        try:
            # Step 2: the call goes through retries and the breaker, always with this key.
            receipt, tries = with_retry(breaker.call, service.refund,
                                        order_id, amount, key)
            ok.append({**receipt, "attempts": tries})  # Step 7: the refunded list
        except PaymentError as e:
            # Step 7: the failed list. retryable says which ones are worth redoing.
            failed.append({"order_id": order_id, "code": e.code,
                           "retryable": e.category != "permanent",
                           "attempts": e.attempts})
    # Step 8 (PARTIAL SUCCESS): not all-or-nothing. Claude sees what worked and what to redo.
    status = "ok" if not failed else "partial_success" if ok else "failed"
    return {"status": status, "summary": f"{len(ok)} of {len(REFUNDS)} refunded",
            "refunded": ok, "failed": failed}


# Demo 1: the batch against a flaky service. Demo 2: the same refunds in an outage.
if __name__ == "__main__":
    service = FlakyPayments(random.Random(SEED))  # half the calls fail, reproducibly
    result = batch_refund(service, CircuitBreaker())
    print(f"status: {result['status']} ({result['summary']})")
    # One row per refund: the receipts first, then the failures.
    for row in result["refunded"] + result["failed"]:
        print(" ", json.dumps(row))
    # The ledger shows it: retries were answered from it, not paid twice.
    paid = sum(r["amount"] for r in service.ledger.values())
    print(f"{service.calls} calls, {len(service.ledger)} payouts, {paid:.2f} paid; "
          f"{service.replays} retries answered from the ledger, not paid twice")

    # Steps 9-11: the service is down, so the breaker opens and fails the rest fast.
    print("\nPayments service down:")
    down, breaker = FlakyPayments(random.Random(SEED), down=True), CircuitBreaker()
    for order_id, amount in REFUNDS.items():  # the same five refunds
        try:
            with_retry(breaker.call, down.refund, order_id, amount, f"k:{order_id}")
        except PaymentError as e:  # TIMEOUT, then CIRCUIT_OPEN once the breaker opens
            print(f"  {order_id}: {e.code} after {e.attempts} attempt(s)")
    print(f"  {down.calls} calls reached the service; the breaker failed the rest fast")
