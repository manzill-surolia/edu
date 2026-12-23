"""
C1.3 · The five tool definitions Claude sees, and the code behind them

Every result names the order it is about and gives exact values: 47.5, "in transit", "R-001". Those results are the only
place the case facts are copied from (facts/case_facts.py). A failed call says what was not done.
"""

from __future__ import annotations

import json

from backend import store

IDS = {"customer_id": {"type": "string", "description": "From get_customer"},
       "order_id": {"type": "string", "description": "As the customer wrote it, for example O-12345"}}


def _tool(name: str, description: str, properties: dict) -> dict:
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}}


TOOLS = [
    _tool("get_customer",
          "Find the customer by the email they wrote from. Returns customer_id, name and email. Call this first: every "
          "other tool needs the customer_id.",
          {"email": {"type": "string"}}),
    _tool("lookup_order",
          "Read one order as it is now: status, due date, days_late, tracking number and who added it, total. People can "
          "change an order while you talk, so call it again before you answer a question about a delivery.", IDS),
    _tool("check_billing",
          "Compare what the card was charged with the order's total. Returns charged, overcharge (0 means the charge is "
          "right) and the reason. Use it when a customer says the amount is wrong.", IDS),
    _tool("process_refund",
          "Pay an overcharge back to the card. Take the amount from check_billing; it can't be more than the overcharge. "
          "Returns the refund's reference, the amount paid and its status.",
          IDS | {"amount": {"type": "number", "description": "In dollars"}}),
    _tool("escalate_to_human",
          "Open a ticket for a person, for an issue your tools can't solve, for example a late order that has no tracking "
          "number. Returns the ticket's reference and the team that works on it.",
          IDS | {"issue": {"type": "string", "enum": list(store.TEAMS)}}),
]


def ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def read_result(content) -> dict:
    """The JSON object inside a tool result's content. {} when it holds plain text or nothing."""
    try:
        data = json.loads(content[0]["text"]) if content else {}
    except (KeyError, TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def call_tool(name: str, args: dict) -> dict:
    """Run one tool. Always returns {"content": [...], "isError": bool}; a failure is a result too."""
    ids = (args.get("customer_id", ""), args.get("order_id", ""))
    try:
        if name == "get_customer":
            return ok(store.customer(args["email"]))
        if name == "lookup_order":
            return ok(store.order(*ids))
        if name == "check_billing":
            return ok(store.billing(*ids))
        if name == "process_refund":
            return ok(store.pay_refund(*ids, float(args["amount"])))
        if name == "escalate_to_human":
            return ok(store.open_ticket(*ids, args["issue"]))
        return fail(f"There is no tool called {name}.")
    except KeyError as problem:
        return fail(f"The call has no {problem}. Nothing was done.")
    except (LookupError, TimeoutError, TypeError, ValueError) as problem:
        return fail(str(problem))
