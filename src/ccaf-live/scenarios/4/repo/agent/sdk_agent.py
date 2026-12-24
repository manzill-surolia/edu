"""
The same agent on the Claude Agent SDK: the real Read, Write, Edit, Grep and Glob, and real MCP servers

  python -m mcp_server.which_servers --live   an agent that uses the code-index server
  python -m agent.boilerplate --live          an agent whose writes go through the hooks

You bring the prompt, the options and the hooks. The SDK calls Claude, runs the tools and sends the results back, so
the loop in agent/loop.py and the tools in agent/coding_tools.py are not used here. Only the two hook functions are
shared.
"""

from __future__ import annotations

import json

from agent.loop import Hooks
from claude_env import MODEL, require_key


def sdk_hooks(hooks: Hooks) -> dict:
    """Our two functions in the SDK's form: async, with three arguments, tied to an event and to some tools."""
    from claude_agent_sdk import HookMatcher

    def as_sdk_hook(function):
        async def hook(event, tool_use_id, context):
            return function(event)
        return hook

    # on_failure="block": if the guard itself crashes, the write is refused. The default would let it through.
    return {"PreToolUse": [HookMatcher(matcher=hooks.matcher, hooks=[as_sdk_hook(hooks.before)], on_failure="block")],
            "PostToolUse": [HookMatcher(matcher=hooks.matcher, hooks=[as_sdk_hook(hooks.after)])]}


# Runs one task on the Claude Agent SDK: query() with ClaudeAgentOptions, and our hooks if given.
# Called through ask() below: ask(task, hooks=hooks, cwd=ws.root, ...) in agent/boilerplate.py,
# and ask(QUESTION, cwd=ROOT, max_turns=10, **options) in mcp_server/which_servers.py.
async def _ask(prompt: str, hooks: Hooks | None, options: dict) -> str:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, ToolUseBlock, query

    if hooks:
        options["hooks"] = sdk_hooks(hooks)
    answer = "[no result]"
    # setting_sources=[]: none of your own Claude Code settings are loaded into this run.
    async for message in query(prompt=prompt, options=ClaudeAgentOptions(model=MODEL, setting_sources=[], **options)):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    print(f"    {block.name}({json.dumps(block.input)[:100]})")
        elif isinstance(message, ResultMessage):
            answer = message.result or f"[stopped: {message.subtype}]"
    return answer


def ask(prompt: str, *, hooks: Hooks | None = None, **options) -> str:
    """Send one task to a real Agent SDK agent and return its answer. `options` go to ClaudeAgentOptions."""
    import asyncio

    require_key()
    return asyncio.run(_ask(prompt, hooks, options))
