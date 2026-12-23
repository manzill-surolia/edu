"""
The same research team on the Claude Agent SDK. An extra, not one of the numbered pages.

The numbered pages run the subagents with the plain Messages API, so that you can see every step. In a real project
the Agent SDK does that work: it has the Agent tool, the loops and the isolated contexts built in. You only
describe the team.

  python agent_sdk_team.py          prints the team, no key needed
  python agent_sdk_team.py --live   real Claude: needs `pip install claude-agent-sdk` and the key in .env
"""

from __future__ import annotations

import asyncio
import importlib
import json

from claude_env import LIVE, MODEL, require_key
from team import QUESTION, ToolError

scoped = importlib.import_module("03_scoped_tools")  # the tool lists and verify_fact from S3.3
SERVER = "research"
SYSTEM = ("You coordinate a research team. Delegate with the Agent tool; never answer from memory. Start independent subagents in the "
          "same reply. A subagent sees only the prompt you write: give synthesis every finding in full, with url and date. "
          "Then have report-writer write the report, with a url for every claim.")


def full_name(tool: str) -> str:
    """Agent SDK name of a tool that comes from an MCP server."""
    return f"mcp__{SERVER}__{tool}"


def sdk_tool(name: str):
    """Wrap one of our functions as an in-process MCP tool. A failure is returned with is_error, not raised."""
    from claude_agent_sdk import tool

    definition, function = scoped.TOOLS[name]

    @tool(name, definition["description"], definition["input_schema"])
    async def run(args: dict) -> dict:
        try:
            output, failed = function(**args), False
        except ToolError as exc:
            output, failed = exc.info, True
        return {"content": [{"type": "text", "text": json.dumps(output, ensure_ascii=False)}], "is_error": failed}

    return run


async def coordinator_only_delegates(hook_input, _tool_use_id, _context) -> dict:
    """The research tools belong to the session, so the coordinator could call them too. agent_id is only
    present inside a subagent: without it the call comes from the coordinator, and it is refused."""
    if hook_input.get("agent_id"):
        return {}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "Research is done by subagents: use the Agent tool."}}


def build_options():
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher, create_sdk_mcp_server

    return ClaudeAgentOptions(
        model=MODEL,
        system_prompt=SYSTEM,
        tools=["Agent"],  # the only built-in tool in this session: no Bash, no files
        # allowed_tools pre-approves calls, it doesn't restrict them. The exam's version of this line has "Task".
        allowed_tools=["Agent", *(full_name(name) for name in scoped.TOOLS)],
        permission_mode="dontAsk",  # anything not pre-approved is refused; nobody is there to ask
        mcp_servers={SERVER: create_sdk_mcp_server(SERVER, tools=[sdk_tool(name) for name in scoped.TOOLS])},
        # Here is the restriction: each subagent gets only the tools in its own list.
        agents={name: AgentDefinition(description=spec["description"], prompt=spec["prompt"],
                                      tools=[full_name(t) for t in spec["tools"]],
                                      disallowedTools=None if spec["tools"] else ["mcp__*"])  # report-writer: none at all
                for name, spec in scoped.TEAM.items()},
        hooks={"PreToolUse": [HookMatcher(matcher=f"mcp__{SERVER}__.*", hooks=[coordinator_only_delegates], on_failure="block")]},
        setting_sources=[],  # don't load this computer's CLAUDE.md and settings
        env={"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1",  # subagents don't start subagents of their own
             "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"},  # the coordinator waits for their reports
        max_turns=20,
        max_budget_usd=3.0,
    )


async def main() -> None:
    from claude_agent_sdk import AssistantMessage, ResultMessage, ToolUseBlock, query

    async for message in query(prompt=QUESTION, options=build_options()):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    who = "  subagent" if message.parent_tool_use_id else "coordinator"
                    print(f"{who} -> {block.name}: {block.input.get('subagent_type') or block.input}")
        elif isinstance(message, ResultMessage):
            print(f"\n{message.result or message.subtype}\n\n{message.num_turns} turns, ${message.total_cost_usd or 0:.2f}")


if __name__ == "__main__":
    if LIVE:
        require_key()
        asyncio.run(main())
    else:
        print("coordinator: Agent")
        for name, spec in scoped.TEAM.items():
            print(f"{name}: {', '.join(full_name(t) for t in spec['tools']) or 'no tools'}")
