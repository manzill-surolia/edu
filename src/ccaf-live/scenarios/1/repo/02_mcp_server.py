"""
S1.2 · An MCP server whose tools say when to use them, and why they failed
Scenario 1 · Customer Support Resolution Agent

WHAT THE EXAM TESTS
  - Claude picks a tool by its description: say what it does, what it takes, and when to use another one.
  - A failed call returns isError: true plus errorCategory (transient, validation, business, permission),
    isRetryable, and a message that says what to do next.
  - "Nothing found" is a successful result. Reporting it as an error starts pointless retries.

EXAM TRAP
  One generic error for everything ("Operation failed"). Claude then can't tell a timeout, which a retry
  fixes, from a refund rule, which no retry will ever fix.

RUN
  python 02_mcp_server.py          scripted replies, no key needed
  python 02_mcp_server.py --live   real Claude handles the timeout
  python 02_mcp_server.py --serve  the same tools as a real MCP server over stdio, for example for Claude Code:
                                   claude mcp add support -- python /full/path/to/02_mcp_server.py --serve
"""

from __future__ import annotations

import json
import re
import sys

import backend
from claude_env import get_client, reply, text, tool_use
from support_agent import run_agent

TEXT, NUMBER, OPTIONAL_TEXT = {"type": "string"}, {"type": "number"}, {"type": ["string", "null"]}


def tool(name: str, description: str, /, **props: dict) -> dict:
    # Step 2: The schema does the simple checks. Every field is listed in "required" and unknown fields are
    # refused; a field that may be missing allows null. strict makes the Claude API hold Claude to this.
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


# Step 1: The description is what Claude chooses by. Each one says what the tool is for, the input format,
# what comes back, and which tool to use instead when this one is wrong.
TOOLS = [
    tool("get_customer",
         "Find a customer. Pass the email whenever you have it: only an email match verifies who is writing. Pass a "
         "name only if there is no email; several customers can share one. Returns a list, empty if nobody matches. "
         "Call it before lookup_order or process_refund. For an order number use lookup_order.",
         email=OPTIONAL_TEXT, name=OPTIONAL_TEXT),
    tool("lookup_order",
         "Get one order by order_id, format A-1234: item, total in dollars, status, delivery date. It does not find "
         "customers or list a customer's orders: use get_customer for the person, and ask for the order number.",
         order_id=TEXT),
    tool("process_refund",
         "Pay money back for ONE order of a verified customer. amount is in dollars, more than 0 and at most what is "
         "left of the order total. Call lookup_order first. It cannot be undone. Not for exchanges or store credit.",
         customer_id=TEXT, order_id=TEXT, amount=NUMBER),
    tool("escalate_to_human",
         "Hand the case to a person: the customer asks for one, policy doesn't cover the request, or you can't make "
         "progress. customer_id is null if the customer isn't verified. summary must make sense without the chat.",
         customer_id=OPTIONAL_TEXT, reason=TEXT, summary=TEXT),
]
SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}
OUTAGES: list[str] = []  # put a tool name here and its next call times out, to try out the error path


def ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(category: str, retryable: bool, message: str) -> dict:
    """isRetryable answers one question: could this same call work if it is simply sent again?"""
    error = {"errorCategory": category, "isRetryable": retryable, "message": message}
    return {"content": [{"type": "text", "text": json.dumps(error)}], "isError": True}


def input_problem(name: str, args: dict) -> str | None:
    # Step 3: Check what a schema can't, before touching the backend. The message shows the right form, so
    # Claude can correct the call. Not every MCP client uses strict, so missing fields are checked too.
    if set(args) != set(SCHEMAS[name]["required"]):
        return f"{name} needs exactly these fields: {', '.join(SCHEMAS[name]['required'])}."
    if "order_id" in args and not re.fullmatch(r"A-\d{4}", str(args["order_id"])):
        return f"order_id {args['order_id']!r} is not valid. Use the format A-1234, or ask the customer for it."
    if "amount" in args and not (isinstance(args["amount"], (int, float)) and args["amount"] > 0):
        return "amount must be a number of dollars above 0."
    if name == "get_customer" and not (args["email"] or args["name"]):
        return "Pass an email or a name. If you have neither, ask the customer for the email."
    return None


def find_customers(email: str | None, name: str | None) -> dict:
    # Step 5: No match is an answer, not a failure: the search worked and found nobody. So the list is
    # empty and isError stays false. A name match shows no emails, because it may be the wrong person.
    everyone = backend.CUSTOMERS.values()
    if email:
        return {"matches": [dict(c) for c in everyone if c["email"] == email.strip().lower()], "matched_by": "email"}
    found = [c for c in everyone if c["name"].lower() == name.strip().lower()]
    return {"matches": [{"customer_id": c["customer_id"], "name": c["name"]} for c in found], "matched_by": "name"}


def refund(customer_id: str, order_id: str, amount: float) -> dict:
    """The backend's refund, plus one rule: all refunds of an order together can't exceed its total.
    That also makes a repeated full refund harmless, for example after a timeout."""
    paid = sum(r["amount"] for r in backend.REFUNDS if r["order_id"] == order_id)
    if paid and paid + amount > backend.lookup_order(order_id)["total"]:
        raise ValueError(f"${paid:.2f} of order {order_id} is already refunded")
    return backend.process_refund(customer_id, order_id, amount)


HANDLERS = {"get_customer": find_customers, "lookup_order": backend.lookup_order,
            "process_refund": refund, "escalate_to_human": backend.escalate_to_human}


def call_tool(name: str, args: dict) -> dict:
    """What the MCP server does for tools/call. It always returns a result, never a crash."""
    if name not in HANDLERS:
        return fail("validation", False, f"There is no tool {name}.")
    if problem := input_problem(name, args):
        return fail("validation", False, problem)

    # Step 4: Name the kind of failure. Only a transient one is worth the same call again. For a business
    # rule the message is written so that Claude can explain it to the customer.
    try:
        if name in OUTAGES:
            OUTAGES.remove(name)
            raise TimeoutError
        return ok(HANDLERS[name](**args))
    except (TimeoutError, ConnectionError):
        return fail("transient", True, "The system did not answer in time. Try the same call once more.")
    except PermissionError as exc:
        return fail("permission", False, f"Not allowed: {exc}. Do not share details of that order.")
    except LookupError as exc:
        return fail("validation", False, f"Not found: {exc}. Check the number with the customer.")
    except ValueError as exc:
        return fail("business", False, f"Refund rule: {exc}. Explain this to the customer.")


def serve() -> None:
    """Offer exactly these definitions to any MCP client over stdio. Needs: pip install mcp"""
    import asyncio

    import mcp.types as types
    from mcp.server.lowlevel import Server
    from mcp.server.stdio import stdio_server

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[
            types.Tool(name=t["name"], description=t["description"], input_schema=t["input_schema"]) for t in TOOLS])

    async def on_call(ctx, params):
        result = call_tool(params.name, params.arguments or {})
        return types.CallToolResult(content=[types.TextContent(type="text", text=b["text"]) for b in result["content"]],
                                    is_error=result["isError"])

    async def main():
        server = Server("support", on_list_tools=list_tools, on_call_tool=on_call)
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    asyncio.run(main())


def show(step: int, name: str, args: dict) -> None:
    result = call_tool(name, args)
    data = json.loads(result["content"][0]["text"])
    print(f"[{step}] {name}({', '.join(str(v) for v in args.values())})")
    if result["isError"]:
        print(f"      isError: {data['errorCategory']}, retryable: {data['isRetryable']}\n      {data['message']}")
    else:
        print(f"      ok: {json.dumps(data)}")


SYSTEM = ("You are a support agent. Verify the customer first, then resolve the request. When a tool fails, read "
          "isRetryable: if true, repeat the call once; if false, change the call or explain the problem. Be brief.")
# Scripted Claude: the first lookup times out, so it sends the same call again.
SCRIPT = [
    reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com", "name": None})),
    reply("tool_use", tool_use("t2", "lookup_order", {"order_id": "A-1004"})),
    reply("tool_use", tool_use("t3", "lookup_order", {"order_id": "A-1004"})),
    reply("end_turn", text("Your USB hub (A-1004) was delivered on 8 December.")),
]


def traced(name: str, args: dict) -> dict:
    # Step 6: isError and the reason go back to Claude as the tool result. The code doesn't decide what
    # happens next: Claude reads the category and repeats the call, corrects it, or explains it.
    result = call_tool(name, args)
    data = json.loads(result["content"][0]["text"])
    print(f"[6]   {name} -> " + (f"{data['errorCategory']} error" if result["isError"] else "ok"))
    return result


def main() -> None:
    print(f"[1] {len(TOOLS)} tools, each with its own job:")
    for t in TOOLS:
        print(f"      {t['name']}: {t['description'].split('. ')[0]}.")
    print(f"[2] escalate_to_human: customer_id is {' or '.join(SCHEMAS['escalate_to_human']['properties']['customer_id']['type'])}")

    backend.reset()
    show(3, "lookup_order", {"order_id": "1001"})
    OUTAGES.append("lookup_order")
    show(4, "lookup_order", {"order_id": "A-1001"})
    show(4, "process_refund", {"customer_id": "C-501", "order_id": "A-1003", "amount": 62.0})
    show(4, "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 90.0})
    show(5, "get_customer", {"email": "nobody@example.com", "name": None})

    print("[6] now with an agent; the first order lookup times out")
    OUTAGES.append("lookup_order")
    run = run_agent(get_client(SCRIPT), "asha@example.com here. Has my hub, order A-1004, arrived?",
                    system=SYSTEM, tools=TOOLS, call_tool=traced)
    print(f"      answer: {run.answer}")


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else main()
