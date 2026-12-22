"""
Topic 4.3 · Tool error handling, idempotency, and partial success
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - A failing tool returns a tool_result with is_error: true and a message Claude can act on (what went
    wrong, whether retrying helps, what to do instead). It never raises out of the agent loop or returns "".
  - Errors are classified: retryable (timeout, 429, 503) vs. not (bad input, not found, permission denied).
  - Side-effecting tools take an idempotency key, so a retried call (by the SDK, the agent or a human) can't
    charge, email or create twice.
  - Batch tools report partial success per item, so Claude retries only the failures.

KEY IDEAS
  - Every tool_use gets a tool_result, including failures; with parallel calls, all results go back in ONE
    user message. Dropping a failed result breaks the conversation.
  - Error text is a prompt: "Order ORD-1 not found. Check the number with the user." beats "Error 404".
  - Distractor: "retry everything 5 times". Retrying a validation error wastes turns; retrying a
    non-idempotent charge double-bills.

RUN
  python errors_and_idempotency.py    offline: simulated payment API with flaky failures
"""
import hashlib
import json
import random

# ---------------------------------------------------------------------------
# Error categories. The tool maps every failure to one of these, and puts the
# category and the advice into the result text the model reads.
# ---------------------------------------------------------------------------
RETRYABLE = {"timeout", "rate_limited", "unavailable"}
ADVICE = {
    "timeout": "Temporary. Retry the same call with the same idempotency_key.",
    "rate_limited": "Temporary. Wait, then retry with the same idempotency_key.",
    "unavailable": "Temporary outage. Retry once; if it fails again, tell the user.",
    "invalid_input": "Not retryable. Fix the arguments named in detail.",
    "not_found": "Not retryable. Confirm the id with the user.",
    "declined": "Not retryable. The card was declined; ask for another payment method.",
}


class ToolError(Exception):
    def __init__(self, category: str, detail: str):
        super().__init__(detail)
        self.category, self.detail = category, detail


# ---------------------------------------------------------------------------
# A fake payment backend with an idempotency store. The key is the whole
# trick: the backend remembers key -> result, so the second call with the same
# key returns the first result instead of charging again. Here the network
# "loses" some responses AFTER the charge succeeded, the classic double-charge
# trap that idempotency exists to defuse.
# ---------------------------------------------------------------------------
class PaymentAPI:
    def __init__(self, seed: int = 7):
        self.rng = random.Random(seed)
        self.done: dict[str, dict] = {}
        self.charges = 0

    def charge(self, invoice_id: str, cents: int, idempotency_key: str) -> dict:
        if idempotency_key in self.done:
            return {**self.done[idempotency_key], "replayed": True}
        if not invoice_id.startswith("INV-"):
            raise ToolError("not_found", f"Invoice {invoice_id} does not exist.")
        if cents <= 0:
            raise ToolError("invalid_input", "amount_cents must be a positive integer.")
        if invoice_id == "INV-DECLINE":
            raise ToolError("declined", "Card declined by the issuer.")
        if self.rng.random() < 0.3:
            raise ToolError("unavailable", "Payment service returned 503 before charging.")
        self.charges += 1
        result = {"invoice_id": invoice_id, "charged_cents": cents, "charge_no": self.charges}
        self.done[idempotency_key] = result
        if self.rng.random() < 0.3:
            raise ToolError("timeout", "Response lost after the charge was made.")
        return result


def idempotency_key(invoice_id: str, cents: int) -> str:
    # Derived from the business intent, not random: the same intent -> the same key, across retries
    # and even across agent restarts.
    return hashlib.sha256(f"charge:{invoice_id}:{cents}".encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# The tool handler the agent loop calls. It NEVER raises: every outcome becomes
# a tool_result block, with is_error set on failure.
# ---------------------------------------------------------------------------
def run_tool(api: PaymentAPI, tool_use_id: str, args: dict) -> dict:
    try:
        key = args.get("idempotency_key") or idempotency_key(args["invoice_id"], args["amount_cents"])
        out = api.charge(args["invoice_id"], args["amount_cents"], key)
        return {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(out)}
    except ToolError as e:
        body = {"error": e.category, "detail": e.detail, "retryable": e.category in RETRYABLE,
                "advice": ADVICE[e.category]}
        return {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True, "content": json.dumps(body)}


# ---------------------------------------------------------------------------
# Partial success: a batch tool returns one entry per item, so the model (or
# your loop) retries only what failed and reports the rest as done.
# ---------------------------------------------------------------------------
def charge_many(api: PaymentAPI, items: list[dict], max_attempts: int = 4) -> dict:
    report = {}
    for it in items:
        for attempt in range(1, max_attempts + 1):
            res = run_tool(api, f"toolu_{it['invoice_id']}", it)
            body = json.loads(res["content"])
            if not res.get("is_error"):
                report[it["invoice_id"]] = {"ok": True, "attempts": attempt, **body}
                break
            if not body["retryable"]:
                report[it["invoice_id"]] = {"ok": False, "attempts": attempt, "error": body["error"], "advice": body["advice"]}
                break
        else:
            report[it["invoice_id"]] = {"ok": False, "attempts": max_attempts, "error": "gave_up"}
    succeeded = sum(r["ok"] for r in report.values())
    return {"succeeded": succeeded, "failed": len(report) - succeeded, "items": report}


if __name__ == "__main__":
    api = PaymentAPI()
    batch = [
        {"invoice_id": "INV-100", "amount_cents": 4999},
        {"invoice_id": "INV-101", "amount_cents": 1250},
        {"invoice_id": "INV-DECLINE", "amount_cents": 800},
        {"invoice_id": "BAD-1", "amount_cents": 100},
        {"invoice_id": "INV-102", "amount_cents": 0},
    ]
    print(json.dumps(charge_many(api, batch), indent=2))
    # Each successful invoice was charged exactly once, however many retries it took.
    print(f"\nbackend charges made: {api.charges} (one per successful invoice, no doubles)")
