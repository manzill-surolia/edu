"""
S1.2 · An MCP server whose tools say when to use them, and why they failed
Domain 2 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Claude picks a tool by its description: say what it does, what it
    takes and returns, show an example question, and say when to use
    another tool.
  - A failed call returns isError: true plus errorCategory (transient,
    validation, business, permission), isRetryable, and a message that
    says what to do next.
  - A search that worked and matched nobody (get_customer) is a
    successful result: an empty list. As an error it starts retries.

KEY IDEAS
  - The category decides the next move: retry a transient error, correct
    a validation error, explain a business rule.
  - Distractor: "return one generic error such as Operation failed".
    Wrong: Claude can't tell a timeout, which a retry fixes, from a
    refund rule, which no retry will ever fix.
  - Distractor: "retry every failed call a few times inside the tool".
    Wrong for all but transient errors: the same bad order number fails
    every time.
  - Distractor: "merge both look-ups into one lookup_entity tool". A
    valid design, but too much work for a first step: thin descriptions
    are the cause, so fix those first.
  - Distractor: "add few-shot examples, or a router that picks the tool
    by keyword". Wrong as a first step: neither repairs the descriptions
    Claude chooses by.

RUN
  python -m mcp_server.server          scripted replies, no key needed
  python -m mcp_server.server --live   real Claude handles the timeout
  python -m mcp_server.server --serve  a real MCP server with these tools,
                                       behind the refund guard of S1.3
"""

from __future__ import annotations

import json
import re
import sys
from types import SimpleNamespace

from backend import store
from mcp_server.errors import fail, ok
from mcp_server.schemas import SCHEMAS, TOOLS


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


def get_customer(email: str | None, name: str | None) -> dict:
    # Step 5: No match is an answer, not a failure: the search worked and found nobody. So the list is
    # empty and isError stays false. A name match shows no emails, because it may be the wrong person.
    if email:
        return {"matches": store.find_by_email(email), "matched_by": "email"}
    return {"matches": [{"customer_id": c["customer_id"], "name": c["name"]} for c in store.find_by_name(name)], "matched_by": "name"}


def escalate_to_human(customer_id: str | None, reason: str, root_cause: str, refund_amount: float | None,
                      recommended_action: str, **case) -> dict:
    """case: exact values that agent/handoff.py adds. Claude can't send any: input_problem() refuses unknown fields."""
    note = {"root_cause": root_cause, "refund_amount": refund_amount, "recommended_action": recommended_action}
    return store.open_ticket(customer_id, reason, note | case)


HANDLERS = {"get_customer": get_customer, "lookup_order": store.lookup_order,
            "process_refund": store.process_refund, "escalate_to_human": escalate_to_human}


def call_tool(name: str, args: dict) -> dict:
    """What the MCP server does for tools/call. It always returns a result, never a crash."""
    if name not in HANDLERS:
        return fail("validation", False, f"There is no tool {name}.")
    if problem := input_problem(name, args):
        return fail("validation", False, problem)

    # Step 4: Name the kind of failure. Only a transient one is worth the same call again. For a business
    # rule the message is written so that Claude can explain it to the customer.
    try:
        return ok(HANDLERS[name](**args))
    except (TimeoutError, ConnectionError):
        return fail("transient", True, "The system did not answer in time. Try the same call once more.")
    except PermissionError as exc:
        return fail("permission", False, f"Not allowed: {exc}. Do not share details of that order.")
    except LookupError as exc:
        # An order id that doesn't exist isn't an empty search: the input is wrong, and no retry fixes it.
        return fail("validation", False, f"Not found: {exc}. Check the number with the customer.")
    except ValueError as exc:
        return fail("business", False, f"Refund rule: {exc}. Explain this to the customer.")


def guarded_call(guard, name: str, args: dict) -> dict:
    """One call from an MCP client. Another client doesn't bring our hooks, so the server puts the guard in front."""
    from agent.loop import use_tool

    if name not in HANDLERS or input_problem(name, args):
        return call_tool(name, args)  # refused with the reason; the guard judges complete calls only
    return use_tool(SimpleNamespace(id="", name=name, input=args), call_tool, guard.before_tool, guard.after_tool)


def serve() -> None:
    """Offer exactly these definitions to any MCP client over stdio. Needs: pip install mcp"""
    import asyncio

    import mcp.types as types
    from mcp.server.lowlevel import Server
    from mcp.server.stdio import stdio_server

    from hooks.refund_guard import RefundGuard

    guard = RefundGuard()  # every client starts its own server process, so nobody shares a "verified"

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[
            types.Tool(name=t["name"], description=t["description"], input_schema=t["input_schema"]) for t in TOOLS])

    async def on_call(ctx, params):
        result = guarded_call(guard, params.name, params.arguments or {})
        return types.CallToolResult(content=[types.TextContent(type="text", text=b["text"]) for b in result["content"]],
                                    is_error=result["isError"])

    async def main():
        server = Server("support", on_list_tools=list_tools, on_call_tool=on_call)
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    asyncio.run(main())


def main() -> None:
    from agent.loop import run_agent
    from agent.prompts import SYSTEM
    from claude_env import get_client
    from demo import mcp_calls
    from explain import explained
    from mcp_server.errors import read_result

    say = explained({
        1: "Claude chooses a tool by its description, so every tool says what it is for and when another one is right.",
        2: "A field that can be missing allows null, so Claude never has to make up a value.",
        3: "The input is checked before the backend is touched. The message shows the right form, so Claude can correct the call.",
        4: "The error names its kind. Only a transient one is worth the same call again.",
        5: "Nobody found is an answer, not a failure: an empty list, and isError stays false.",
        6: "Claude reads the category of the error and decides itself: repeat the call, correct it, or explain it.",
    })
    say(f"[1] {len(TOOLS)} tools, each with its own job:")
    for t in TOOLS:
        print(f"      {t['name']}: {t['description'].split('. ')[0]}.")
    say(f"[2] escalate_to_human: customer_id is {' or '.join(SCHEMAS['escalate_to_human']['properties']['customer_id']['type'])}")

    store.reset()
    for step, outage, name, args in mcp_calls.CALLS:
        store.OUTAGES.extend(outage)
        result = call_tool(name, args)
        data = read_result(result)
        say(f"[{step}] {name}({', '.join(str(v) for v in args.values())})")
        if result["isError"]:
            print(f"      isError: {data['errorCategory']}, retryable: {data['isRetryable']}\n      {data['message']}")
        else:
            print(f"      ok: {json.dumps(data)}")

    def traced(name: str, args: dict) -> dict:
        # Step 6: isError and the reason go back to Claude as the tool result. The code doesn't decide what
        # happens next: Claude reads the category and repeats the call, corrects it, or explains it.
        result = call_tool(name, args)
        say(f"[6]   {name} -> " + (f"{read_result(result)['errorCategory']} error" if result["isError"] else "ok"))
        return result

    say("[6] now with an agent; the first order lookup times out")
    store.OUTAGES.append("lookup_order")
    run = run_agent(get_client(mcp_calls.SCRIPT), mcp_calls.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=traced)
    print(f"      answer: {run.answer}")


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else main()
