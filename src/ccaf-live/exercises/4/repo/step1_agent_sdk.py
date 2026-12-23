"""
The team from step 1 in the Claude Agent SDK. Live only: it always calls real Claude.

  python step1_agent_sdk.py --live

The SDK supplies the Agent tool, the loops and the fresh context for each subagent. You supply the definitions.
"""

from __future__ import annotations

import json
import sys

import sources
from claude_env import LIVE, MODEL, require_key
from step1_coordinator import AGENTS, COORDINATOR, QUESTION


def build_options():
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher, create_sdk_mcp_server, tool

    def as_mcp(name: str):
        """Wrap one tool from sources.py. A failure goes back as an error result, not an exception."""
        spec = sources.TOOLS[name]

        @tool(name, spec["description"], spec["input_schema"])
        async def handler(args):
            try:
                return {"content": [{"type": "text", "text": json.dumps(sources.run_tool(name, args))}]}
            except LookupError as exc:
                return {"content": [{"type": "text", "text": str(exc)}], "is_error": True}

        return handler

    async def subagents_only(event, tool_use_id, context):
        """The coordinator sees the research tools too: the server belongs to the whole session. Keep it to
        delegating. agent_id is only there when the call comes from a subagent."""
        if event.get("agent_id"):
            return {}
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": "Delegate this to a subagent with the Agent tool."}}

    server = create_sdk_mcp_server("research", tools=[as_mcp(name) for name in sources.TOOLS])
    mcp_names = {name: f"mcp__research__{name}" for name in sources.TOOLS}
    return ClaudeAgentOptions(
        model=MODEL,
        system_prompt=COORDINATOR["prompt"],
        tools=["Agent"],  # the only built-in tool: no Bash, no Write
        # allowed_tools means "don't ask for permission". The subagents' tools are here too: listing a tool in
        # AgentDefinition gives it to the subagent but doesn't approve it.
        allowed_tools=["Agent", *mcp_names.values()],
        # "fork" would copy the whole conversation into the subagent. This exercise is about fresh contexts.
        disallowed_tools=["Agent(fork)"],
        agents={name: AgentDefinition(description=a["description"], prompt=a["prompt"],
                                      tools=[mcp_names[t] for t in a["tools"]])
                for name, a in AGENTS.items()},
        mcp_servers={"research": server},
        hooks={"PreToolUse": [HookMatcher(matcher="mcp__research__.*", hooks=[subagents_only])]},
        setting_sources=[],  # don't load your own CLAUDE.md and settings into the example
        max_turns=20,
    )


async def main() -> None:
    from claude_agent_sdk import AssistantMessage, ResultMessage, ToolUseBlock, query

    async for message in query(prompt=QUESTION, options=build_options()):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock) and block.name in ("Agent", "Task"):
                    print(f"coordinator -> {block.input.get('subagent_type')}: {block.input.get('description')}")
        elif isinstance(message, ResultMessage):
            print(message.result or f"stopped: {message.subtype}")


if __name__ == "__main__":
    if not LIVE:
        sys.exit("This file only runs with real Claude: python step1_agent_sdk.py --live")
    require_key()
    import asyncio

    asyncio.run(main())
