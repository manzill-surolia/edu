"""
Where the hook is registered: which tools pass through it.

One table says which hook runs for which tools.
  - agent/loop.py reads it.
  - So does the Claude Agent SDK (ClaudeAgentOptions.hooks),
    which then runs the loop for you with the same guard.

Run:
  python -m agent.options          what the Agent SDK is given, no key
  python -m agent.options --live   real Claude, in the Claude Agent SDK
"""

from __future__ import annotations

from claude_env import LIVE, MODEL, require_key

PREFIX = "mcp__support__"  # the Agent SDK and Claude Code name an MCP tool mcp__<server>__<tool>
GUARDED = f"{PREFIX}(lookup_order|process_refund)"  # the calls that need a verified customer
RECORDED = f"{PREFIX}get_customer"  # the one result that can verify a customer


def quiet(line: str) -> None:
    """The default log: say nothing."""


#   Good practice: Tie each hook only to its own tools, by the full tool name (mcp__<server>__<tool> for an MCP tool): PreToolUse to stop a call, PostToolUse to read a result.

#   Bad practice: Matching the guard to every tool, get_customer too: it then blocks the one call that can verify a customer, so no order can ever be looked up or refunded.

# hooks_for(): builds the table that says which hook runs for which tools.
#   def hooks_for(...)  makes a function with this name; main() in
#                       agent/loop.py and _ask() below run it
#   guard               input: the VerifyFirst object with the two hooks
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> dict             returns {event: [(matcher, function)]}; a matcher
#                       is a pattern for the tool's full name
def hooks_for(guard, log=quiet) -> dict:
    # Step 1:

    # We tie guard.before_tool to PreToolUse on the GUARDED tools (lookup_order, process_refund) and guard.after_tool to PostToolUse on RECORDED (get_customer).
    #   {"PreToolUse": [...], ...}    a dict: a hook event leads to a list
    #   (GUARDED, guard.before_tool)  a pair: the matcher, then the hook
    #   (RECORDED, guard.after_tool)  the pair that reads the result
    hooks = {"PreToolUse": [(GUARDED, guard.before_tool)], "PostToolUse": [(RECORDED, guard.after_tool)]}

    # The run prints the table, so you can see which tool names each hook watches: first the PreToolUse pattern, GUARDED.
    log(f"[1] PreToolUse  on {GUARDED}")

    # Then we log the PostToolUse pattern, RECORDED.
    log(f"[1] PostToolUse on {RECORDED}")

    # We return the table; agent/loop.py and the Agent SDK both read it.
    return hooks


async def _ask(message: str, guard) -> str:
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, ResultError, ResultMessage, create_sdk_mcp_server, query, tool

    from agent.prompts import SYSTEM
    from mcp_server.tools import TOOLS, call_tool

    def as_sdk_tool(t: dict):
        async def handler(args: dict) -> dict:
            result = call_tool(t["name"], args)
            return {"content": result["content"], "is_error": result["isError"]}
        return tool(t["name"], t["description"], t["input_schema"])(handler)

    def as_sdk_hook(fn):
        async def hook(event, tool_use_id, context):
            return fn(event)
        return hook

    table = hooks_for(guard)
    # For each hook event, turn every (matcher, function) pair of the table into the SDK's HookMatcher.
    sdk_hooks = {}
    for event, pairs in table.items():
        matchers = []
        for m, fn in pairs:
            matchers.append(HookMatcher(matcher=m, hooks=[as_sdk_hook(fn)], on_failure="block"))
        sdk_hooks[event] = matchers
    options = ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, max_turns=12,
        tools=[], setting_sources=[],  # no built-in tools, and none of your own Claude Code settings
        mcp_servers={"support": create_sdk_mcp_server("support", tools=[as_sdk_tool(t) for t in TOOLS])},
        allowed_tools=[PREFIX + t["name"] for t in TOOLS],  # these run without asking; a hook's deny still wins
        # If the guard itself crashes, on_failure="block" stops the call.
        # The default would let it through.
        hooks=sdk_hooks)
    answer = "[no result]"
    try:
        async for item in query(prompt=message, options=options):
            if isinstance(item, ResultMessage):
                answer = item.result or f"[stopped: {item.subtype}]"
    except ResultError as exc:  # the run ended in an error, for example a refused API request
        answer = f"[stopped: {exc}]"
    return answer


def ask(message: str, guard) -> str:
    """One request through the Claude Agent SDK, with the guard's two hooks registered."""
    import asyncio

    require_key()
    return asyncio.run(_ask(message, guard))


def main() -> None:
    from backend import store
    from demo.refund_request import REQUEST
    from hooks.verify_first import VerifyFirst
    from mcp_server.tools import TOOLS

    print("tools:", *[PREFIX + t["name"] for t in TOOLS], sep="\n  ")
    print(f"hooks:\n  PreToolUse  on {GUARDED}\n  PostToolUse on {RECORDED}")
    if LIVE:
        store.reset()
        guard = VerifyFirst(log=print)
        print(f"customer: {REQUEST}\nanswer: {ask(REQUEST, guard)}")
        print(f"refunds paid: {[(r['customer_id'], r['order_id'], r['amount']) for r in store.REFUNDS]}")


if __name__ == "__main__":
    main()
