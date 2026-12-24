"""
An MCP server whose tools say when to use them, and why they failed.

Each call is checked, run against backend/, and always gets a result.
  - A failure names its kind, so Claude knows if a retry can work.
  - --serve offers the same tools to any MCP client, behind the guard.

Run:
  python -m mcp_server.server          scripted replies, no key needed
  python -m mcp_server.server --live   real Claude handles the timeout
  python -m mcp_server.server --serve  a real MCP server with these tools,
                                       behind hooks/refund_guard.py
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
    # Step 3: Catch validation errors (invalid input) before touching the backend, with a message that shows the right form.
    #
    #   Some mistakes a schema can't see: Claude may send order_id "1001" without the A-, and a reply that says "Use the format A-1234" lets it correct the call instead of guessing.
    #
    #   Good practice: check tool inputs in code before touching the backend, and answer a bad one with the right format, so Claude can correct the call instead of guessing.
    #   Bad practice: passing a malformed id straight to the backend, or replying only "invalid input": Claude can't tell what to fix, so it repeats or guesses.
    #
    #   The fix is to check each call against the tool's rules first and say the problem in words: input_problem(name, args) returns it, or None when the call is fine.
    # Exactly the fields in SCHEMAS[name]["required"]: not every MCP client uses strict, so missing or extra fields are checked here too.
    if set(args) != set(SCHEMAS[name]["required"]):
        return f"{name} needs exactly these fields: {', '.join(SCHEMAS[name]['required'])}."
    # An order_id must look like A-1234; the message shows the form, or tells Claude to ask the customer for it.
    if "order_id" in args and not re.fullmatch(r"A-\d{4}", str(args["order_id"])):
        return f"order_id {args['order_id']!r} is not valid. Use the format A-1234, or ask the customer for it."
    # An amount must be a number of dollars above 0.
    if "amount" in args and not (isinstance(args["amount"], (int, float)) and args["amount"] > 0):
        return "amount must be a number of dollars above 0."
    # get_customer needs an email or a name to search by.
    if name == "get_customer" and not (args["email"] or args["name"]):
        return "Pass an email or a name. If you have neither, ask the customer for the email."
    # None means the call is well formed and may go on to the backend.
    return None


def get_customer(email: str | None, name: str | None) -> dict:
    # Step 5: Return valid empty results when nobody matches: an empty list, with isError false.
    #
    #   A search for nobody@example.com works and finds no one: that is a successful query with no matches, an answer Claude can act on by asking for another email, not a failure to retry.
    #
    #   Good practice: return "nothing found" as a normal result (an empty list, isError false), so Claude asks the user for other details instead of retrying.
    #   Bad practice: marking an empty search as an error: Claude treats it as a failure and may retry a search that will keep finding nothing.
    #
    #   The fix is to return the list of matches as it is, empty or not, and let call_tool wrap it in ok(data): get_customer(email, name) does the search.
    # An email search returns full records from store.find_by_email(email); an empty list is still a normal answer.
    if email:
        return {"matches": store.find_by_email(email), "matched_by": "email"}
    # A name search, store.find_by_name(name), shows only ids and names: two customers can share one, so it may be the wrong person.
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

    # Step 4: Return structured error metadata that names each failure: transient, validation, business or permission errors.
    #
    #   A timeout of the order system and a refund above the order total both fail, but only the timeout may work if sent again; a bare "Operation failed" would leave Claude guessing whether to retry, correct the call or explain.
    #
    #   Good practice: label each tool error with its kind and whether a retry can help, so Claude knows whether to retry, fix the call or explain it to the user.
    #   Bad practice: a bare "Operation failed" for every error: Claude can't tell a timeout from a broken rule, so it retries what can't work or gives up too soon.
    #
    #   The fix is to turn each kind of exception into fail(category, retryable, message), in call_tool(name, args).
    # HANDLERS[name](**args) runs the tool against backend/store.py; a normal answer goes back as ok(data), with isError false.
    try:
        return ok(HANDLERS[name](**args))
    # A timeout or a lost connection is transient: isRetryable is true, so the same call once more may work.
    except (TimeoutError, ConnectionError):
        return fail("transient", True, "The system did not answer in time. Try the same call once more.")
    # Someone else's order is a permission error: no retry, and Claude must not share its details.
    except PermissionError as exc:
        return fail("permission", False, f"Not allowed: {exc}. Do not share details of that order.")
    except LookupError as exc:
        # An order id that doesn't exist isn't an empty search: the input is wrong, and no retry fixes it.
        return fail("validation", False, f"Not found: {exc}. Check the number with the customer.")
    # A broken refund rule from backend/store.py is a business error, with a message Claude can explain to the customer.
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
        # Step 6: Use the MCP isError flag pattern for communicating tool failures back to the agent.
        #
        #   In this run the first look-up of Asha's hub A-1004 times out; the result goes back to Claude with isError true and errorCategory "transient", and it is Claude, reading that, that sends the same call once more.
        #
        #   Good practice: send a tool failure back to Claude as a tool result with isError true and the reason, so Claude can decide what to do next.
        #   Bad practice: letting the exception crash the agent, or returning the error as a normal result: the agent stops, or Claude takes the error text for real data.
        #
        #   The fix is to hand the result of call_tool(name, args) back unchanged, so the loop gives Claude isError and the reason: traced(name, args) does that here.
        # call_tool(name, args) always returns a result: isError, and on a failure the errorCategory, isRetryable and message.
        result = call_tool(name, args)
        # read_result(result) opens the error's JSON so the run can print its errorCategory; the result itself is not changed.
        say(f"[6]   {name} -> " + (f"{read_result(result)['errorCategory']} error" if result["isError"] else "ok"))
        return result

    say("[6] now with an agent; the first order lookup times out")
    store.OUTAGES.append("lookup_order")
    run = run_agent(get_client(mcp_calls.SCRIPT), mcp_calls.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=traced)
    print(f"      answer: {run.answer}")


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else main()
