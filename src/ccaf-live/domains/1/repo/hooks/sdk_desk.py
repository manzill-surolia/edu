"""
D1.5 · The same hooks in the Claude Agent SDK, which runs them for you

  python -m hooks.sdk_desk          prints the hooks the SDK is given, no key needed
  python -m hooks.sdk_desk --live   real Claude works on CL-311 (needs claude-agent-sdk and the key in .env)

The SDK calls a hook with three arguments: the event, the id of the tool call and a context. Our hooks need only the event,
so a small wrapper is all that is new. A matcher has to name the tool as the SDK does, mcp__desk__pay_out: with pay_out
alone the hook would never run, and nothing would say so.
"""

from __future__ import annotations

from backend import store
from claude_env import LIVE, MODEL, require_key
from hooks.payout_desk import SYSTEM, desk_hooks, request_for
from hooks.run_hooks import Hook
from loop.agent_loop import quiet
from subagents.sdk_team import SERVER, full_name
from tools import payout_tools

CLAIM_ID = "CL-311"


def sdk_matcher(hook: Hook) -> str:
    return "|".join(full_name(tool) for tool in hook.matcher.split("|"))


def build_options(log=quiet):
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, create_sdk_mcp_server, tool

    def as_callback(hook: Hook):
        async def callback(event, tool_use_id, context):
            return hook.run(event)
        return callback

    def as_sdk_tool(t: dict):
        async def handler(args: dict) -> dict:
            result = payout_tools.call_tool(t["name"], args)
            return {"content": result["content"], "is_error": result["isError"]}
        return tool(t["name"], t["description"], t["input_schema"])(handler)

    hooks: dict[str, list] = {}
    for hook in desk_hooks(log):
        # on_failure="block" on the cap: if that hook crashes, the payout stops. Without it the call would go on
        hooks.setdefault(hook.event, []).append(
            HookMatcher(matcher=sdk_matcher(hook), hooks=[as_callback(hook)], on_failure=hook.on_failure))
    return ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, max_turns=12, hooks=hooks,
        tools=[], setting_sources=[],  # no built-in tools, and none of your own Claude Code settings
        mcp_servers={SERVER: create_sdk_mcp_server(SERVER, tools=[as_sdk_tool(t) for t in payout_tools.TOOLS])},
        allowed_tools=[full_name(t["name"]) for t in payout_tools.TOOLS],  # no question asked; a hook's deny still wins
        permission_mode="dontAsk")


async def work() -> str:
    from claude_agent_sdk import ResultMessage, query

    answer = "[no result]"
    async for message in query(prompt=request_for(CLAIM_ID), options=build_options(log=print)):
        if isinstance(message, ResultMessage):
            answer = message.result or f"[no answer: {message.subtype}]"
    return answer


def main() -> None:
    if not LIVE:
        for hook in desk_hooks():
            print(f"{hook.event} on {sdk_matcher(hook)}\n  {hook.job}" + ("; if it crashes, the call is blocked" if hook.on_failure else ""))
        return
    import asyncio

    from claude_agent_sdk import ClaudeSDKError

    require_key()
    store.reset()
    try:
        print(f"answer: {asyncio.run(work())}")
    except ClaudeSDKError as problem:  # for example the turn limit or a refused request
        print(f"[stopped early: {problem}]")
    print(f"result: {store.outcome(CLAIM_ID)}")


if __name__ == "__main__":
    main()
