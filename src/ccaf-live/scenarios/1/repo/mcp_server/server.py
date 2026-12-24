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


#   Good practice: check tool inputs in code before touching the backend, and answer a bad one with the right format, so the model can correct the call instead of guessing.

#   Bad practice: passing a malformed id straight to the backend, or replying only "invalid input": the model can't tell what to fix, so it repeats or guesses.

# We define input_problem(): it checks a call's input before the backend is touched, and returns what is wrong as text, or None when nothing is (-> str | None).
def input_problem(name: str, args: dict) -> str | None:
    # Step 3:

    # If the fields sent are not exactly the schema's required fields (set() compares them in any order), the message names the fields it needs.
    if set(args) != set(SCHEMAS[name]["required"]):
        return f"{name} needs exactly these fields: {', '.join(SCHEMAS[name]['required'])}."

    # An order_id must look like A-1234 (re.fullmatch checks the whole text); the message shows the form, or tells the model to ask the customer for it (`!r` prints the value with its quotes).
    if "order_id" in args and not re.fullmatch(r"A-\d{4}", str(args["order_id"])):
        return f"order_id {args['order_id']!r} is not valid. Use the format A-1234, or ask the customer for it."

    # An amount must be a number of dollars (an int or a float, as isinstance checks) above 0.
    if "amount" in args and not (isinstance(args["amount"], (int, float)) and args["amount"] > 0):
        return "amount must be a number of dollars above 0."

    # get_customer needs an email or a name to search by.
    if name == "get_customer" and not (args["email"] or args["name"]):
        return "Pass an email or a name. If you have neither, ask the customer for the email."

    # None means the call is well formed and may go on to the backend.
    return None


#   Good practice: return "nothing found" as a normal result (an empty list, isError false), so the model asks the user for other details instead of retrying.

#   Bad practice: marking an empty search as an error: the model treats it as a failure and may retry a search that will keep finding nothing.

# We define get_customer(): it finds customers by email, or by name when there is no email, and returns the matches and how they were found (-> dict).
def get_customer(email: str | None, name: str | None) -> dict:
    # Step 5:

    # With an email, store.find_by_email() gives the matches, an empty list if nobody matches, marked matched_by "email".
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


# We define call_tool(): what the MCP server does for tools/call; it always returns a result (-> dict), never a crash.
def call_tool(name: str, args: dict) -> dict:
    # If HANDLERS has no tool by that name, we return a validation error that no retry fixes (fail() with False).
    if name not in HANDLERS:
        return fail("validation", False, f"There is no tool {name}.")

    # If input_problem() finds something wrong, we return it as a validation error (`:=` keeps the answer in problem and tests it in one go).
    if problem := input_problem(name, args):
        return fail("validation", False, problem)

    #   Good practice: label each tool error with its kind and whether a retry can help, so the model knows whether to retry, fix the call or explain it to the user.

    #   Bad practice: a bare "Operation failed" for every error: the model can't tell a timeout from a broken rule, so it retries what can't work or gives up too soon.

    # Step 4:

    # We run the tool's handler from HANDLERS with the input (`**` passes a dict as named arguments), and ok() wraps its answer as a normal result.
    try:
        return ok(HANDLERS[name](**args))

    # A timeout or a lost connection is transient: isRetryable is true, so the same call once more may work.
    except (TimeoutError, ConnectionError):
        return fail("transient", True, "The system did not answer in time. Try the same call once more.")

    # Someone else's order is a permission error: no retry, and the model must not share its details.
    except PermissionError as exc:
        return fail("permission", False, f"Not allowed: {exc}. Do not share details of that order.")

    # An order id that doesn't exist isn't an empty search: the input is wrong, and no retry fixes it.
    except LookupError as exc:
        return fail("validation", False, f"Not found: {exc}. Check the number with the customer.")

    # A broken refund rule from backend/store.py is a business error, with a message the model can explain to the customer.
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


# We define main(): it shows the tools, runs one call for each kind of result, then lets an agent meet a timeout.
def main() -> None:
    # We import run_agent(), the agent loop that calls the model and runs the tools it asks for.
    from agent.loop import run_agent

    # SYSTEM is the support agent's system prompt.
    from agent.prompts import SYSTEM

    # get_client() gives the scripted client, or the real one with --live.
    from claude_env import get_client

    # mcp_calls holds the test calls (CALLS), and the agent run's REQUEST and scripted replies (SCRIPT).
    from demo import mcp_calls

    # We import explained(), which makes a print() that puts a step's note above that step's first line.
    from explain import explained

    # read_result() opens the JSON object inside a tool result.
    from mcp_server.errors import read_result

    # say prints like print(), and above the first line that starts with [n] it prints note n of this dict.
    say = explained({
        1: "Claude chooses a tool by its description, so every tool says what it is for and when another one is right.",
        2: "A field that can be missing allows null, so Claude never has to make up a value.",
        3: "The input is checked before the backend is touched. The message shows the right form, so Claude can correct the call.",
        4: "The error names its kind. Only a transient one is worth the same call again.",
        5: "Nobody found is an answer, not a failure: an empty list, and isError stays false.",
        6: "Claude reads the category of the error and decides itself: repeat the call, correct it, or explain it.",
    })

    # We print the [1] line with the number of tools.
    say(f"[1] {len(TOOLS)} tools, each with its own job:")

    # For each tool we print its name and the first sentence of its description (split('. ')[0]).
    for t in TOOLS:
        print(f"      {t['name']}: {t['description'].split('. ')[0]}.")

    # We print the [2] line: the types escalate_to_human's customer_id accepts, joined as "string or null".
    say(f"[2] escalate_to_human: customer_id is {' or '.join(SCHEMAS['escalate_to_human']['properties']['customer_id']['type'])}")

    # store.reset() puts the backend back to its starting data.
    store.reset()

    # Each item of mcp_calls.CALLS holds the step it shows, the tools that are down, the tool and its arguments.
    for step, outage, name, args in mcp_calls.CALLS:
        # store.OUTAGES.extend(outage) makes each listed tool time out on its next call.
        store.OUTAGES.extend(outage)

        # call_tool() runs the call, as the MCP server does for tools/call.
        result = call_tool(name, args)

        # read_result() opens the JSON inside the result.
        data = read_result(result)

        # We print the [step] line: the tool and its argument values, joined with commas.
        say(f"[{step}] {name}({', '.join(str(v) for v in args.values())})")

        # An error prints its errorCategory, isRetryable and message; any other result prints ok and its data as JSON (json.dumps).
        if result["isError"]:
            print(f"      isError: {data['errorCategory']}, retryable: {data['isRetryable']}\n      {data['message']}")
        else:
            print(f"      ok: {json.dumps(data)}")

    #   Good practice: send a tool failure back to the model as a tool result with isError true and the reason, so the model can decide what to do next.

    #   Bad practice: letting the exception crash the agent, or returning the error as a normal result: the agent stops, or the model takes the error text for real data.

    # We define traced(): it runs call_tool() and prints the kind of result each call got, for the [6] lines (-> dict).
    def traced(name: str, args: dict) -> dict:
        # Step 6:

        # call_tool() runs the call; an error comes back as a result with isError true, not as an exception.
        result = call_tool(name, args)

        # read_result(result) opens the error's JSON so the run can print its errorCategory; the result itself is not changed.
        say(f"[6]   {name} -> " + (f"{read_result(result)['errorCategory']} error" if result["isError"] else "ok"))

        # We return the result unchanged, so the model reads isError and the reason itself.
        return result

    # We print the [6] line: now an agent runs, and its first order lookup times out.
    say("[6] now with an agent; the first order lookup times out")

    # We put lookup_order in store.OUTAGES, so its next call raises a TimeoutError.
    store.OUTAGES.append("lookup_order")

    # run_agent() runs the agent with get_client()'s client (scripted, or real with --live) and traced as its call_tool, so each call is printed.
    run = run_agent(get_client(mcp_calls.SCRIPT), mcp_calls.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=traced)

    # We print the agent's answer.
    print(f"      answer: {run.answer}")


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else main()
