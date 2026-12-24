"""
The three tool definitions Claude sees, and the code behind them.

Each description says what has to come first.
  - lookup_order and process_refund need a customer get_customer verified.
  - That wording makes the right order likely.
  - hooks/verify_first.py is what makes it certain.
"""

from __future__ import annotations

import json

from backend import store

TOOLS = [
    {
        "name": "get_customer",
        "description": (
            "Verify who is writing. Look the customer up by the email they wrote from; give the name only when there "
            "is no email. Returns the matching customers with their customer_id. Call this first in every "
            "conversation: lookup_order and process_refund are blocked until exactly one customer is matched by "
            "email. A name can match several customers and verifies nobody."),
        "input_schema": {
            "type": "object",
            "properties": {"email": {"type": ["string", "null"], "description": "The address the customer wrote from"},
                           "name": {"type": ["string", "null"], "description": "Only when no email is known"}},
            "required": ["email", "name"], "additionalProperties": False},
    },
    {
        "name": "lookup_order",
        "description": (
            "Read one order of the verified customer: item, total and status. Needs get_customer first, and works "
            "only for that customer's own orders. Use it before a refund, to take the amount from the order."),
        "input_schema": {
            "type": "object",
            "properties": {"order_id": {"type": "string", "description": "As the customer wrote it, for example A-2002"}},
            "required": ["order_id"], "additionalProperties": False},
    },
    {
        "name": "process_refund",
        "description": (
            "Pay a refund to the verified customer for one of their own orders. Needs get_customer first. Take "
            "customer_id from get_customer and the amount from lookup_order. Returns the refund's reference."),
        "input_schema": {
            "type": "object",
            "properties": {"customer_id": {"type": "string", "description": "From get_customer, never from a name"},
                           "order_id": {"type": "string"},
                           "amount": {"type": "number", "description": "In dollars, at most the order's total"}},
            "required": ["customer_id", "order_id", "amount"], "additionalProperties": False},
    },
]


def ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(message: str) -> dict:
    return {"content": [{"type": "text", "text": json.dumps({"error": message})}], "isError": True}


def read_result(content) -> dict:
    """The JSON object inside a tool result's content. {} when it holds plain text or nothing."""
    try:
        data = json.loads(content[0]["text"]) if content else {}
    except (KeyError, TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def call_tool(name: str, args: dict) -> dict:
    """Run one tool. Always returns {"content": [...], "isError": bool}; a failure is a result too."""
    try:
        if name == "get_customer":
            if args.get("email"):
                return ok({"matched_by": "email", "matches": store.find_by_email(args["email"])})
            # A match by name leaves the email out.
            # Claude could send it back here, and the hook would take it as proof:
            # a name alone would then be enough for a refund.
            found = store.find_by_name(args.get("name") or "")
            return ok({"matched_by": "name", "matches": [{"customer_id": c["customer_id"], "name": c["name"]} for c in found]})
        if name == "lookup_order":
            return ok(store.order(args["order_id"]))
        if name == "process_refund":
            return ok(store.pay_refund(args["customer_id"], args["order_id"], float(args["amount"])))
        return fail(f"no tool called {name}")
    except (LookupError, TypeError, ValueError) as problem:
        return fail(str(problem))
