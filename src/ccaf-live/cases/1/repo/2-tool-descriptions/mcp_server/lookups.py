"""
C1.2 · The code behind the two tools: one small record, or the whole list

The code is the same whichever descriptions Claude read. A wrong pick doesn't fail: the history tool
answers with 25 orders nobody asked for. So this mistake shows in the size of the results, not in an error log.
"""

from __future__ import annotations

import json

from backend import store
from mcp_server.order_tools import MANY, ONE


def ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(message: str) -> dict:
    return {"content": [{"type": "text", "text": json.dumps({"error": message})}], "isError": True}


def call_tool(name: str, args: dict) -> dict:
    """Run one tool. Always returns {"content": [...], "isError": bool}; a failure is a result too."""
    try:
        if name == ONE:
            return ok(store.one_order(args["verified_customer_id"], args["order_id"]))
        if name == MANY:
            orders = store.order_history(args["verified_customer_id"], int(args.get("limit_months") or 12))
            return ok({"orders": orders, "total_count": len(orders)})
        return fail(f"no tool called {name}")
    except KeyError as missing:
        return fail(f"{name} needs {missing}")
    except (LookupError, TypeError, ValueError) as problem:
        return fail(str(problem))


def orders_in(result: dict) -> int:
    """How many orders a tool result carries back to Claude."""
    data = json.loads(result["content"][0]["text"])
    return len(data["orders"]) if "orders" in data else int("order_id" in data)
