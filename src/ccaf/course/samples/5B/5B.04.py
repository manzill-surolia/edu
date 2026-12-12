"""5B.04 · Designing the Propagation Contract

Problem: A coordinator books a hotel stay through three agents (inventory,
payments and loyalty), and each one fails differently: the hotel is full, the
payment gateway's reply is lost after the charge went through, and the loyalty
account is under review. If errors cross agent boundaries as free text or raw
exceptions, the coordinator has to parse messages to decide what to do, a
retried charge can bill the card twice, and nothing ties the failures to one
booking.

Solution: Every error that crosses an agent boundary travels in one structured
envelope: code, severity, retryable, origin, trace id, the span path and an
idempotency key. A severity policy turns the envelope into an action (retry,
fallback, escalate or abort) with no string parsing, and a raw exception becomes
a fatal UNCONTRACTED envelope. Idempotency keys make retried writes safe: the
charge whose reply was lost is retried and still applies once. The trace id ties
the whole booking together.

Flow:
  Each call: call the agent -> envelope on failure -> policy picks the action -> retry with the same key ↺
  Room:      Harbour View is full -> fall back to Quayside Inn
  Charge:    reply lost after commit -> retry finds the key in the ledger -> charged once
  Points:    account under review -> escalate to loyalty-ops

Run: python 5B.04.py (offline, standard library only).
"""

# Standard library: json prints the trace; uuid makes ids; dataclasses and Enum
# define the envelope and its severities.
import json
import uuid
from dataclasses import asdict, dataclass, field  # the envelope type
from enum import Enum


# SEVERITY: what kind of failure this is. POLICY maps each one to an action.
class Severity(str, Enum):
    TRANSIENT = "transient"  # the same request may succeed
    DEGRADED = "degraded"  # a lesser result is acceptable
    BLOCKED = "blocked"  # a person must decide
    FATAL = "fatal"  # continuing would do harm


# THE ENVELOPE: the one shape every error takes when it crosses an agent boundary.
@dataclass(frozen=True)
class ErrorEnvelope:
    code: str  # a stable, machine-readable code, e.g. PAYMENT_TIMEOUT
    severity: Severity  # decides the action, through POLICY
    retryable: bool  # whether the same request may be sent again
    message: str  # for people reading logs; code never parses it
    origin: str  # the agent that raised it
    trace_id: str  # one id for the whole task, across every agent
    span: str  # the agent path, e.g. "coordinator>payments"
    idempotency_key: str | None = None  # set on writes, so a retry can't apply twice
    detail: dict = field(default_factory=dict)  # data the action needs, e.g. an alternative


# The exception that carries an envelope across the boundary.
class ContractError(Exception):
    # Keep the readable message, and attach the envelope for the coordinator.
    def __init__(self, envelope: ErrorEnvelope) -> None:
        super().__init__(envelope.message)
        self.envelope = envelope


# SEVERITY POLICY: the coordinator reacts to fields, never to message text.
POLICY = {
    Severity.TRANSIENT: {"action": "retry", "max_attempts": 3},  # up to 3 tries in all
    Severity.DEGRADED: {"action": "fallback"},  # use the alternative the envelope names
    Severity.BLOCKED: {"action": "escalate"},
    Severity.FATAL: {"action": "abort"},
}

# The demo's shared state: the booking's trace, the payment ledger, and a switch
# that makes the network lose one reply.
TRACE: list[dict] = []  # one event per attempt, for the whole booking
LEDGER: dict[str, dict] = {}  # IDEMPOTENCY STORE: key -> the charge it created
NETWORK = {"lose_next_reply": True}  # the first charge's reply will be lost


# The payments agent. Its reply is lost once, after the charge has already been made.
def charge(card: str, amount: float, *, key: str, ctx: dict) -> dict:
    """A payment write. The store makes it safe to call twice with the same key."""
    # Step 8: a retry with the same key finds the existing charge and returns it.
    if key in LEDGER:
        return {**LEDGER[key], "replayed": True}  # same key: return, don't charge
    LEDGER[key] = {"charge_id": f"ch_{len(LEDGER) + 1}", "amount": amount}  # committed
    # Step 7: the charge is committed, but the reply never arrives: a transient fault.
    if NETWORK.pop("lose_next_reply", False):  # committed, but the reply is lost
        raise ContractError(ErrorEnvelope(
            "PAYMENT_TIMEOUT", Severity.TRANSIENT, True, "no reply from the gateway",
            "payments", ctx["trace_id"], ctx["span"] + ">payments", key))  # with the key
    return LEDGER[key]


# The inventory agent. Harbour View is full: DEGRADED, because an alternative exists.
def reserve_room(hotel: str, *, ctx: dict) -> dict:
    # Step 5: the first-choice hotel is full; the envelope names an alternative.
    if hotel == "Harbour View":
        raise ContractError(ErrorEnvelope(
            "ROOM_UNAVAILABLE", Severity.DEGRADED, False, "Harbour View is full",
            "inventory", ctx["trace_id"], ctx["span"] + ">inventory",  # origin, trace
            detail={"alternative": "Quayside Inn"}))  # what the fallback will use
    return {"hotel": hotel, "room": "412"}  # any other hotel has a room


# The loyalty agent. The account is under review: BLOCKED, so a person must decide.
def award_points(member: str, *, ctx: dict) -> dict:
    # Step 10: the envelope says which queue should take the case.
    raise ContractError(ErrorEnvelope(
        "ACCOUNT_FLAGGED", Severity.BLOCKED, False, "loyalty account under review",
        "loyalty", ctx["trace_id"], ctx["span"] + ">loyalty",  # origin, trace, span
        detail={"member": member, "queue": "loyalty-ops"}))


# The coordinator's side of the contract: every agent call goes through here.
def call(step: str, fn, *args, ctx: dict, **kwargs):
    """The coordinator's side of the contract: one place that applies the policy."""
    # Up to max_attempts tries; a retryable failure loops back here (step 4).
    for attempt in range(1, POLICY[Severity.TRANSIENT]["max_attempts"] + 1):
        try:
            result = fn(*args, ctx=ctx, **kwargs)  # Step 1: call the agent
            TRACE.append({"step": step, "attempt": attempt, "ok": True})  # traced too
            return result
        except ContractError as e:
            env = e.envelope  # Step 2: a contracted failure arrives as an envelope
        except Exception as e:  # UNCONTRACTED: a raw exception crossed the boundary
            # Wrap it as FATAL: an error with no contract can't be handled safely.
            env = ErrorEnvelope("UNCONTRACTED", Severity.FATAL, False, repr(e),
                                fn.__name__, ctx["trace_id"], ctx["span"])
        # Step 3: the severity alone decides the action; the message is never parsed.
        action = POLICY[env.severity]["action"]
        TRACE.append({"step": step, "attempt": attempt, "code": env.code,  # what failed
                      "severity": env.severity.value, "action": action,
                      "span": env.span})
        if action == "retry" and env.retryable:
            continue  # Step 4: retry with the SAME idempotency key
        if action == "fallback":  # Step 6: try the alternative the envelope names
            return call(step + " (fallback)", fn, env.detail["alternative"], ctx=ctx)
        if action == "escalate":  # Step 11: hand the case and its envelope to a queue
            return {"escalated_to": env.detail["queue"], "envelope": asdict(env)}
        raise SystemExit(f"abort: {env.code} from {env.origin}")  # FATAL: stop the booking
    raise SystemExit(f"abort: {step} still failing after retries")  # retries ran out


# Book a stay: reserve a room, charge the card, award loyalty points.
if __name__ == "__main__":
    # One trace id for the whole booking; the span path grows as calls go deeper.
    ctx = {"trace_id": uuid.uuid4().hex[:12], "span": "coordinator"}
    booking = uuid.uuid4().hex[:8]  # used to build the charge's idempotency key
    room = call("reserve_room", reserve_room, "Harbour View", ctx=ctx)  # Steps 5-6
    # Steps 7-8: the charge's reply is lost, and the retry reuses the same key.
    paid = call("charge", charge, "card_4242", 389.00, key=f"book-{booking}-charge",
                ctx=ctx)
    points = call("award_points", award_points, "M-7781", ctx=ctx)  # Steps 10-11

    # The trace id ties every event of the booking together.
    print(f"trace {ctx['trace_id']}:")
    for event in TRACE:
        print("  " + json.dumps(event))
    print(f"\nroom:   {room}")  # the fallback hotel
    # Step 9: one charge in the ledger, even though the charge was sent twice.
    print(f"charge: {paid}  (ledger holds {len(LEDGER)} charge)")
    print(f"points: escalated to {points['escalated_to']} with code "
          f"{points['envelope']['code']}")
