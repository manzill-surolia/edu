"""5B.01 · When to Escalate — Trigger Design

Problem: A refunds assistant for a homeware shop gets messages a model shouldn't
settle on its own: a legal threat, an angry repeated demand, a refund over the
limit or on an order under chargeback. If the model alone decides when to hand
over, escalation becomes a mood: it may refund what policy forbids, or keep going
when a person should take the case.

Solution: Make escalation a harness decision. Before any model call, intake
checks the customer's message for hard triggers (legal words) and soft ones
(frustration plus a repeated ask). Before each tool call, a trigger engine
applies a retry ceiling, an allowlist, a denylist, policy checks (the order's
total, the refund window, the amount limit) and a confidence gate. Claude can
also escalate by itself through an ask_for_help tool. Every decision is logged
with the trigger that fired, and an escalated case ends with one closing reply.

Flow:
  Intake:    customer message -> intake triggers -> specialist reply
  Each turn: Claude picks tools -> trigger engine checks -> run or escalate -> results back to Claude ↺
  Escalated: closing call, tools off -> reply to the customer

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats tool results; re matches the intake trigger words.
import json
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Stand-in orders: a small one, one over the refund limit, and one under chargeback.
ORDERS = {"A-1001": {"total": 45.0, "days_since_delivery": 3, "status": "delivered"},
          "A-1002": {"total": 480.0, "days_since_delivery": 5, "status": "delivered"},
          "A-1003": {"total": 89.0, "days_since_delivery": 2, "status": "chargeback"}}

# The trigger settings, kept in code where they can be read, audited and tested.
ALLOW = {"lookup_order"}  # ALLOWLIST: safe to run with no further checks
DENY_STATUS = {"chargeback"}  # DENYLIST: the agent never refunds these orders
REFUND_LIMIT, REFUND_WINDOW_DAYS = 100.0, 30  # largest refund; days after delivery
CONFIDENCE_FLOOR = 0.8  # a refund Claude is less sure of goes to a person
RETRY_CEILING = 2  # failures of one tool before a person takes over
# Intake patterns: legal words are a hard trigger; frustration feeds a soft one.
LEGAL = re.compile(r"\b(lawyer|solicitor|court|sue|chargeback)\b", re.I)
FRUSTRATION = re.compile(r"(ridiculous|unacceptable|again|third time|!!)", re.I)


# Builds a strict tool definition: every property is required, nothing else allowed.
def strict_tool(name: str, description: str, props: dict) -> dict:
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": props,  # the inputs
                             "required": list(props), "additionalProperties": False}}


# The three tools: a safe lookup, a refund the trigger engine checks first, and the
# ask_for_help escape hatch that lets Claude escalate by itself.
TOOLS = [
    strict_tool("lookup_order", "Get an order's total, status and delivery age.",
                {"order_id": {"type": "string"}}),  # allowlisted: runs unchecked
    strict_tool("issue_refund", "Refund part or all of an order. Give your confidence "
                "(0-1) that the refund is justified by what the customer said.",
                {"order_id": {"type": "string"}, "amount": {"type": "number"},
                 "confidence": {"type": "number"}}),  # feeds the confidence gate
    strict_tool("ask_for_help", "Hand the case to a human when you are unsure, the "
                "request is outside policy, or the customer asks for a person.",
                {"reason": {"type": "string"}}),  # Claude says why it escalates
]


# Step 2: the intake triggers, checked on the raw message before Claude sees it.
def intake(message: str, history: list[str]) -> str | None:
    """Triggers checked on the raw message, before any model call."""
    if m := LEGAL.search(message):  # HARD: any legal word escalates at once
        return f"hard: legal language ({m[0]!r})"
    repeats = sum(1 for h in history if h[:30] == message[:30])  # earlier asks like it
    if len(FRUSTRATION.findall(message)) >= 2 and repeats >= 1:  # SOFT: both signals
        return "soft: frustration and a repeated request"
    return None  # no trigger: Claude handles the message


# Step 5: the trigger engine, run before every tool call. The checks run in a fixed
# order, and the first one that fires is the trigger that gets logged.
def check(name: str, args: dict, failures: dict) -> str | None:
    """The trigger engine. Returns the trigger that fired, or None to proceed."""
    if failures.get(name, 0) >= RETRY_CEILING:  # RETRY CEILING
        return f"retry ceiling: {name} failed {failures[name]} times"
    if name in ALLOW:  # ALLOWLIST: no further checks
        return None
    if name == "ask_for_help":  # Claude chose to escalate
        return f"agent asked for help: {args['reason']}"
    order = ORDERS.get(args.get("order_id"))
    if order is None:
        return None  # not a trigger: the tool reports the error itself
    if order["status"] in DENY_STATUS:  # DENYLIST
        return f"denylist: order status is {order['status']}"
    # POLICY CHECKS: the order's total, the refund window, the amount limit.
    if args["amount"] > order["total"]:
        return f"policy: refund {args['amount']} exceeds the order total"
    if order["days_since_delivery"] > REFUND_WINDOW_DAYS:  # delivered too long ago
        return "policy: outside the refund window"
    if args["amount"] > REFUND_LIMIT:  # HARD limit on the amount
        return f"hard: refund {args['amount']} over the {REFUND_LIMIT} limit"
    if args["confidence"] < CONFIDENCE_FLOOR:  # CONFIDENCE GATE
        return f"confidence gate: {args['confidence']} < {CONFIDENCE_FLOOR}"
    return None  # every check passed: run the tool


# Runs a tool that passed the checks. Returns (content, failed).
def run_tool(name: str, args: dict) -> tuple[str, bool]:
    if args.get("order_id") not in ORDERS:  # a failure, which counts toward the ceiling
        return f"no order {args.get('order_id')}", True
    if name == "lookup_order":
        return json.dumps(ORDERS[args["order_id"]]), False
    return f"refunded {args['amount']:.2f} on {args['order_id']}", False  # a pretend refund


# Handles one customer message: intake first, then the agent loop with the trigger
# engine in front of every tool call.
def handle(message: str, history: list[str]) -> str:
    # Steps 1-3: an intake trigger hands the case to a specialist before any model call.
    if trigger := intake(message, history):
        print(f"  ESCALATE at intake [{trigger}]")  # every decision is logged
        return "A specialist will reply within 4 hours."
    messages, failures = [{"role": "user", "content": message}], {}  # failures: tool -> n
    for _ in range(6):  # LOOP BUDGET: at most 6 turns
        # Step 4: Claude reads the conversation and picks its tools.
        response = client.messages.create(
            model=MODEL, max_tokens=8000, tools=TOOLS, messages=messages,
            system="You are a refunds assistant for a homeware shop.")
        messages.append({"role": "assistant", "content": response.content})  # history
        # No tool asked for: Claude's text is the reply.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        results, escalated = [], None  # escalated holds the trigger, if one fires
        for b in response.content:
            if b.type != "tool_use":
                continue  # skip text blocks
            trigger = check(b.name, b.input, failures)  # Step 5: check before running
            # Step 6: a trigger fired, so the tool doesn't run; its result says why.
            if trigger:
                escalated = trigger  # ends the loop after this turn
                print(f"  ESCALATE before {b.name} [{trigger}]")  # logged with its trigger
                out, err = (f"Not run: escalated to a human ({trigger}). Tell the "
                            "customer a specialist will reply within 4 hours."), False
            else:
                # Step 6: no trigger, so the tool runs; failures count toward the ceiling.
                out, err = run_tool(b.name, b.input)
                failures[b.name] = failures.get(b.name, 0) + err
                print(f"  ran {b.name}({b.input}) -> {out}")  # logged too
            # One tool_result per tool_use, tied to its call by tool_use_id.
            results.append({"type": "tool_result", "tool_use_id": b.id,
                            "content": out, "is_error": err})
        messages.append({"role": "user", "content": results})  # Step 7: back to Claude
        # Step 8: after an escalation, one closing call with tools switched off.
        if escalated:
            closing = client.messages.create(  # one closing reply, no more tools
                model=MODEL, max_tokens=4000, tools=TOOLS, tool_choice={"type": "none"},
                messages=messages, system="You are a refunds assistant for a homeware "
                "shop.")
            return "".join(b.text for b in closing.content if b.type == "text")  # Step 9
    return "A specialist will reply within 4 hours."  # loop budget is a trigger too


# Six messages that exercise the triggers; each joins the history afterwards.
if __name__ == "__main__":
    seen: list[str] = []  # earlier messages, for the repeated-ask check
    for message in [
        "Order A-1001 arrived with a chipped mug. Can I get the 45 back?",  # in policy
        "Please refund my 480 for order A-1002, the lamp flickers.",  # over the limit
        "Refund order A-1003 please, it never arrived.",  # chargeback: denylist
        "This is ridiculous, third time asking!! Refund A-1002 now!!",  # frustrated
        "This is ridiculous, third time asking!! Refund A-1002 now!!",  # and repeated
        "My solicitor says you owe me for A-1001.",  # legal word: hard trigger
    ]:
        print(f"\n> {message}")  # Step 1: the customer's message
        print(f"< {handle(message, seen)}")
        seen.append(message)
