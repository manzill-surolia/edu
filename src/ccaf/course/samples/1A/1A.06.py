"""1A.06 · When Workflows Outperform Agents

Problem: An agent that chooses every step costs tokens and time and is hard to
audit, even when the path is predictable: most support messages fall into a few
known types, and checks on a draft reply don't depend on each other.

Solution: Two workflow patterns where code, not the model, owns the control
flow. In routing, a small fast model classifies the request once and code sends
it to a fixed handler, and some handlers need no LLM at all. In parallelization,
independent checks run at the same time and code combines them. Both cost fewer
tokens, finish faster and are easier to audit than an agent choosing each step.

Flow:
  Routing:  small model classifies once -> code picks the handler -> fixed handler replies
  Parallel: draft reply -> tone, promises and privacy checked at once -> code combines verdicts -> send or hold

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses structured replies, time measures the speed-up,
# and ThreadPoolExecutor runs the independent checks at the same time.
import json
import time
from concurrent.futures import ThreadPoolExecutor

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# Two models: a capable one for real answers, and a small fast one for routing.
MODEL = "claude-opus-5-5"
ROUTER_MODEL = "claude-haiku-4-5"  # routing is simple classification: a small model
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment

# Stand-in order data, and the fixed set of routes the classifier must choose from.
ORDERS = {"A-1001": {"status": "shipped", "eta": "2026-10-06"}}
ROUTES = ["order_status", "refund", "product_question", "other"]


# One model call whose reply must match a JSON schema, returned as a dict.
# Extra keyword arguments (such as effort) go into output_config.
def structured(model: str, prompt: str, schema: dict, **kwargs) -> dict:
    response = client.messages.create(
        model=model,  # the router model or the main model
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}],  # a single user prompt
        # json_schema format: the reply is guaranteed to parse and match the schema.
        output_config={"format": {"type": "json_schema", "schema": schema}, **kwargs},
    )
    # The JSON arrives as the text block; parse it into a dict.
    return json.loads(next(b.text for b in response.content if b.type == "text"))


# ---------------------------------------------------------------- routing
# ROUTING (steps 1-3): one cheap classification, then a fixed path per route.
def route(message: str) -> dict:
    # Step 1: the small model classifies the message once, into a fixed enum.
    # The schema: a route from ROUTES (no free text), plus the order id if there is one.
    schema = {
        "type": "object",
        "properties": {
            "route": {"type": "string", "enum": ROUTES},  # must be one of ROUTES
            "order_id": {"type": "string", "description": "e.g. A-1001, or empty"},
        },
        "required": ["route", "order_id"],  # both fields are always present
        "additionalProperties": False,
    }
    # One call to the small, fast model returns the route as a dict.
    return structured(ROUTER_MODEL, f"Route this support message:\n{message}", schema)


# Classify the message, then let code send it down the matching fixed path.
def handle(message: str) -> str:
    r = route(message)
    # Step 2: code, not the model, picks the handler. Step 3: that handler replies.
    # Order status: a plain dictionary lookup.
    if r["route"] == "order_status":  # deterministic: no LLM needed
        order = ORDERS.get(r["order_id"])
        return f"Order {r['order_id']}: {order}" if order else "Order not found."
    # Refund: the same fixed policy reply every time.
    if r["route"] == "refund":        # fixed policy steps, auditable
        return "Refund form sent. Refunds are processed within 5 working days."
    # Product question: the one route that needs the capable model.
    if r["route"] == "product_question":
        response = client.messages.create(  # the capable model writes a real answer
            model=MODEL, max_tokens=16000,
            messages=[{"role": "user", "content": message}],
        )
        return "".join(b.text for b in response.content if b.type == "text")  # its text
    # Anything else goes to a person.
    return "Passed to the support team."


# ---------------------------------------------------------------- parallelization
# PARALLELIZATION (steps 4-7): independent checks on a draft reply, run at the same time.
# Each check asks one question about the draft, and none needs another's answer.
CHECKS = {
    "tone": "Is this reply polite and professional?",  # manners
    "promises": "Does this reply avoid promising dates or money not stated?",  # no made-up offers
    "privacy": "Does this reply avoid revealing anyone else's personal data?",  # no leaks
}


# One check = one model call that returns a pass/fail verdict and a reason.
def run_check(name: str, question: str, draft: str) -> tuple[str, dict]:
    # The verdict's shape: passed (true or false) and a short reason.
    schema = {
        "type": "object",
        "properties": {"passed": {"type": "boolean"}, "reason": {"type": "string"}},  # verdict + why
        "required": ["passed", "reason"],
        "additionalProperties": False,  # nothing else
    }
    # Ask this check's question about the draft; low effort, because each check is simple.
    prompt = f"{question}\n\nReply to check:\n{draft}"
    return name, structured(MODEL, prompt, schema, effort="low")


# Run every check on the draft at once, and pass it only if all of them pass.
def review(draft: str) -> bool:
    start = time.perf_counter()  # time the run to show the parallel speed-up
    # Step 5: the checks don't depend on each other, so they run at the same time.
    with ThreadPoolExecutor() as pool:
        # map() runs run_check on its own thread for each (name, question) pair.
        verdicts = dict(pool.map(lambda kv: run_check(*kv, draft), CHECKS.items()))
    # Print each verdict, then how long all the checks took together.
    for name, v in verdicts.items():
        print(f"  {name:9} {'pass' if v['passed'] else 'FAIL'}  {v['reason']}")
    print(f"  {len(CHECKS)} checks in {time.perf_counter() - start:.1f}s")
    return all(v["passed"] for v in verdicts.values())  # Step 6: code combines verdicts


# Route three different messages, then review one risky draft reply.
if __name__ == "__main__":
    # Steps 1-3 for each message: classify it, pick the handler, reply.
    for msg in ("Where's order A-1001?", "I want my money back",
                "Does the X2 kettle work on 110 V?"):
        print(f"{msg}\n  -> {handle(msg)}\n")
    # Step 4: a draft reply goes in. Step 7: send it, or hold it for an edit.
    print("send" if review("Hi! Your kettle ships Monday, and we'll add a free "
                           "gift worth $50.") else "hold for edit")
