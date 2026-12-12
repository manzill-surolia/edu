"""1D.07 · Designing Programmatic Validation and Enforcement Layers

Problem: An agent's tool calls reach real tools, and many things can go wrong: a
tool that isn't allowed (delete_order), wrong or negative arguments, a refund
over the limit, too many calls a minute, session spend built up from smaller
refunds, or a result that is malformed or leaks a card number. Checks scattered
through the code miss some of these and disagree when several apply at once.

Solution: An enforcement layer wrapped around every tool call. Checks register in
three phases: pre-execution (arguments, policy limits, allowlist), runtime (rate,
session spend) and post-execution (result shape, PII). The strictest verdict wins:
BLOCK stops the call (after execution it withholds the result), ESCALATE queues
it for a human, WARN runs it and logs.

Flow:
  Each call: pre + runtime checks -> strictest verdict wins -> run the tool -> shape + PII checks
  Block:     not allowed, bad args, too fast -> the tool never runs
  Escalate:  over $500, or session over $600 -> held for human review
  Warn:      over the $250 soft limit -> logged, then runs

Run: python 1D.07.py (offline, standard library only).
"""

# Standard library only.
import json  # results are scanned as JSON text
import logging
import re  # the card-number pattern
import time  # call times, for the rate limit
from enum import IntEnum  # verdicts that compare by strictness
from typing import Callable  # the type of a check

# WARN verdicts are logged; the tool still runs.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("enforcement")


# The four verdicts a check can return.
class Verdict(IntEnum):  # ordered by strictness, so max() picks the winner
    ALLOW = 0  # nothing wrong
    WARN = 1  # soft warning: runs, and is logged
    ESCALATE = 2  # escalation trigger: held for human review
    BLOCK = 3  # hard block: never runs (post-execution: the result is withheld)


# A check takes (tool, args, result) and answers (verdict, reason).
Outcome = tuple[Verdict, str]
Check = Callable[[str, dict, object], Outcome]
OK: Outcome = (Verdict.ALLOW, "")  # what a check returns when nothing is wrong
# Dollar limits, then calls per minute. Over SOFT_LIMIT warns; over REFUND_LIMIT escalates.
SOFT_LIMIT, REFUND_LIMIT, SESSION_LIMIT, RATE_PER_MINUTE = 250, 500, 600, 8
CARD = re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b")  # a 16-digit card number

# The shop's tools. delete_order exists, but it is not on the allowlist.
TOOLS: dict[str, Callable[..., dict]] = {
    "get_order": lambda order_id: {"order_id": order_id, "status": "delivered"},  # read
    "issue_refund": lambda order_id, amount: {"refund_id": f"R-{order_id}"},  # money
    "get_customer": lambda customer_id: {"name": "Ana", "card": "4111 1111 1111 1111"},
    "delete_order": lambda order_id: {"deleted": order_id},  # dangerous: not allowed
}
# Pre-execution data: the tools Claude may call, and the exact arguments each takes.
ALLOWLIST = {"get_order": {"order_id"}, "issue_refund": {"order_id", "amount"},
             "get_customer": {"customer_id"}}  # tool -> the arguments it takes
# Post-execution data: the keys a good result from each tool must have.
SHAPE = {"get_order": {"status"}, "issue_refund": {"refund_id"},
         "get_customer": {"name"}}  # tool -> keys a good result must have


# ---------------------------------------------------------------- the layer
# Every tool call goes through this layer. It holds the registered checks and the
# session state that the runtime checks read.
class EnforcementLayer:
    def __init__(self, checks: dict[str, list[Check]]) -> None:
        self.checks = checks  # phase -> registered checks
        self.call_times: list[float] = []  # runtime state: when calls arrived
        self.refunded = 0.0  # runtime state: refund spend this session
        self.review_queue: list[tuple[str, dict]] = []  # escalated calls wait here

    # Runs the checks of some phases and keeps the strictest answer (steps 1-2 and 4).
    def evaluate(self, phases: tuple[str, ...], tool: str, args: dict,
                 result: object = None) -> Outcome:
        """Run every check in these phases. The strictest verdict wins."""
        # Every registered check in these phases gives (verdict, reason, phase).
        found = [(*check(tool, args, result), phase)
                 for phase in phases for check in self.checks[phase]]
        # Step 2: max() by verdict works because the verdicts are ordered by strictness.
        verdict, reason, phase = max(found, key=lambda f: f[0])
        return verdict, f"{phase}: {reason}" if reason else "all checks passed"

    # Wraps one tool call: checks before, the call itself, checks after.
    def guarded_call(self, tool: str, args: dict) -> Outcome:
        self.call_times.append(time.monotonic())  # the rate limit counts this call
        # Step 1: pre-execution and runtime checks, before anything runs.
        verdict, reason = self.evaluate(("pre", "runtime"), tool, args)
        if verdict is Verdict.BLOCK:
            return verdict, reason  # Step 6: the tool never runs
        if verdict is Verdict.ESCALATE:
            self.review_queue.append((tool, args))  # Step 8: waits for a human decision
            return verdict, reason
        if verdict is Verdict.WARN:
            log.warning("running %s anyway: %s", tool, reason)  # Step 10: logged, then runs
        # Step 3: ALLOW or WARN, so run the tool and track the session's refund spend.
        result = TOOLS[tool](**args)
        self.refunded += args["amount"] if tool == "issue_refund" else 0
        # Step 4: post-execution checks cannot undo the call; they stop a bad result.
        post, post_reason = self.evaluate(("post",), tool, args, result)
        return (post, post_reason) if post > verdict else (verdict, reason)  # stricter one


# ---------------------------------------------------------------- the checks
# Each check looks at one thing and returns OK or (verdict, reason).

# Step 5 (pre, BLOCK): the tool is on the allowlist, it has exactly its arguments,
# and a refund amount is positive.
def valid_call(tool: str, args: dict, result: object) -> Outcome:
    if tool not in ALLOWLIST:
        return Verdict.BLOCK, f"{tool} is not on the allowlist"
    if set(args) != ALLOWLIST[tool]:  # missing or extra arguments
        return Verdict.BLOCK, f"expected arguments {sorted(ALLOWLIST[tool])}"
    if tool == "issue_refund" and args["amount"] <= 0:  # no negative refunds
        return Verdict.BLOCK, f"amount must be positive, got {args['amount']}"
    return OK


# Steps 7 and 9 (pre): a big refund escalates; a medium one runs with a warning.
def policy_limit(tool: str, args: dict, result: object) -> Outcome:
    amount = args.get("amount", 0) if tool == "issue_refund" else 0  # only refunds
    if amount > REFUND_LIMIT:  # Step 7: over $500
        return Verdict.ESCALATE, f"${amount} is over the ${REFUND_LIMIT} limit"
    if amount > SOFT_LIMIT:  # Step 9: over $250
        return Verdict.WARN, f"${amount} is over the ${SOFT_LIMIT} soft limit"
    return OK


# Step 5 (runtime, BLOCK): too many calls in the last minute.
def rate_limit(tool: str, args: dict, result: object) -> Outcome:
    recent = sum(t > time.monotonic() - 60 for t in layer.call_times)  # calls in 60 s
    too_many = (Verdict.BLOCK, f"{recent} calls this minute, max {RATE_PER_MINUTE}")
    return too_many if recent > RATE_PER_MINUTE else OK


# Step 7 (runtime, ESCALATE): this refund would take the session's total past $600.
def session_spend(tool: str, args: dict, result: object) -> Outcome:
    total = layer.refunded + (args.get("amount", 0) if tool == "issue_refund" else 0)
    over = (Verdict.ESCALATE, f"session refunds would reach ${total:.0f}")  # for a human
    return over if total > SESSION_LIMIT else OK


# Step 4 (post, BLOCK): the result must have every key this tool's result should have.
def result_shape(tool: str, args: dict, result: object) -> Outcome:
    good = isinstance(result, dict) and SHAPE[tool] <= result.keys()  # has every key
    return OK if good else (Verdict.BLOCK, "unexpected result shape; withheld")


# Step 4 (post, BLOCK): never pass a card number back to the model.
def no_pii(tool: str, args: dict, result: object) -> Outcome:
    leak = CARD.search(json.dumps(result))  # search the result as text
    return (Verdict.BLOCK, "result contains a card number; withheld") if leak else OK


# Register the checks by phase.
# Runtime checks read the layer's session state, so they run alongside the pre checks.
layer = EnforcementLayer({
    "pre": [valid_call, policy_limit],  # before the call: the call itself
    "runtime": [rate_limit, session_spend],  # before the call: the session so far
    "post": [result_shape, no_pii],  # after the call: the result
})

# Nine calls an agent might make, most of them meant to trip a different check.
BATCH = [
    ("get_order", {"order_id": "A-1001"}),  # allowed
    ("issue_refund", {"order_id": "A-1001", "amount": 40}),  # allowed
    ("issue_refund", {"order_id": "A-1002", "amount": -5}),  # blocked: negative amount
    ("delete_order", {"order_id": "A-1003"}),  # blocked: not on the allowlist
    ("issue_refund", {"order_id": "A-1003", "amount": 320}),  # warned: over $250
    ("issue_refund", {"order_id": "A-1004", "amount": 650}),  # escalated: over $500
    ("get_customer", {"customer_id": "C-17"}),  # runs, but the card number is withheld
    ("issue_refund", {"order_id": "A-1005", "amount": 300}),  # escalated: session spend
    ("get_order", {"order_id": "A-1006"}),  # blocked: the 9th call this minute
]

# Run the batch through the layer and print each call's verdict and reason.
if __name__ == "__main__":
    rows = [(tool, args, *layer.guarded_call(tool, args)) for tool, args in BATCH]
    # A table: the call as written, the verdict, and why.
    print(f"\n{'call':<44}{'verdict':<10}reason")
    for tool, args, verdict, reason in rows:
        call = f"{tool}({', '.join(f'{k}={v!r}' for k, v in args.items())})"  # as written
        print(f"{call:<44}{verdict.name:<10}{reason}")
    # The escalated calls (steps 7-8), waiting for a person.
    print("\nHeld for human review:", layer.review_queue)
