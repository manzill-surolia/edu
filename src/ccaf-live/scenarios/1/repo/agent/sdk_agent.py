"""
S1.1 · The same agent on the Claude Agent SDK, which runs the loop of agent/loop.py for you

  python -m agent.sdk_agent          prints what the SDK is given, no key needed
  python -m agent.sdk_agent --live   real Claude works through one refund request

You bring the tools, the prompt and the hooks. The SDK calls Claude, reads stop_reason, runs the tools and sends the
results back, which is why the tools, the guard and the case facts of agent/support_agent.py fit here too.
"""

from __future__ import annotations

from agent.loop import PREFIX
from agent.prompts import SYSTEM
from claude_env import LIVE, MODEL, require_key
from mcp_server.server import TOOLS, call_tool

ALLOWED = [PREFIX + t["name"] for t in TOOLS]  # these run without asking; a hook's deny still wins
GUARDED = f"{PREFIX}(lookup_order|process_refund)"  # PreToolUse: the calls that need a verified customer
RECORDED = f"{PREFIX}.*"  # PostToolUse: every result, because the case facts come from all four tools


async def _ask(message: str, tools, before_tool, after_tool) -> str:
    from claude_agent_sdk import ClaudeAgentOptions, HookMatcher, ResultError, ResultMessage, create_sdk_mcp_server, query, tool

    def as_sdk_tool(t: dict):
        async def handler(args: dict) -> dict:
            result = tools(t["name"], args)
            return {"content": result["content"], "is_error": result["isError"]}
        return tool(t["name"], t["description"], t["input_schema"])(handler)

    async def pre(event, tool_use_id, context):
        return before_tool(event)

    async def post(event, tool_use_id, context):
        return after_tool(event)

    options = ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, max_turns=12,
        tools=[], setting_sources=[],  # no built-in tools, and none of your own Claude Code settings
        mcp_servers={"support": create_sdk_mcp_server("support", tools=[as_sdk_tool(t) for t in TOOLS])},
        allowed_tools=ALLOWED,
        # If the guard itself crashes, on_failure="block" stops the call. The default would let it through.
        hooks={"PreToolUse": [HookMatcher(matcher=GUARDED, hooks=[pre], on_failure="block")],
               "PostToolUse": [HookMatcher(matcher=RECORDED, hooks=[post])]})
    answer = "[no result]"
    try:
        async for item in query(prompt=message, options=options):
            if isinstance(item, ResultMessage):
                answer = item.result or f"[stopped: {item.subtype}]"
    except ResultError as exc:  # the run ended in an error, for example a refused API request
        answer = f"[stopped: {exc}]"
    return answer


def ask(message: str, *, before_tool, after_tool, tools=call_tool) -> str:
    """Send one message to the agent and return its answer. tools(name, input) runs a tool, as in agent/loop.py."""
    import asyncio

    require_key()
    return asyncio.run(_ask(message, tools, before_tool, after_tool))


def main() -> None:
    from agent.support_agent import Conversation
    from backend import store
    from demo.refund_replies import REQUEST

    print("tools it may use:", *ALLOWED, sep="\n  ")
    print(f"hooks: PreToolUse on {GUARDED}\n       PostToolUse on {RECORDED}")
    if LIVE:
        store.reset()
        chat = Conversation(client=None, log=print)  # only its tools, guard and facts: the SDK calls Claude itself
        answer = ask(REQUEST, tools=chat.tools, before_tool=chat.guard.before_tool, after_tool=chat.after_tool)
        print(f"customer: {REQUEST}\nanswer: {answer}\n{chat.facts.block()}")


if __name__ == "__main__":
    main()
