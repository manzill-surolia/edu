"""
The same team on the Claude Agent SDK, with Agent and subagents built in.

The other files run the subagents with the plain Messages API,
so that you can see every step.
  - In a real project the SDK does that work; you describe the team.

Run:
  python -m coordinator.sdk_team          prints the team, no key needed
  python -m coordinator.sdk_team --live   real Claude: needs the key in
                                          .env and claude-agent-sdk
"""

from __future__ import annotations

import json

from claude_env import LIVE, MODEL, require_key
from coordinator.brief import QUESTION
from subagents.team import TEAM
from tools.mcp_server import SERVER, full_name
from tools.scoped import TOOLBOX, call_tool

SYSTEM = ("You coordinate a research team. Delegate with the Agent tool; never answer from memory. Start independent "
          "subagents in the same reply. A subagent sees only the prompt you write: give synthesis every finding in full, "
          "with url and date. Then have report-writer write the report, with a url for every claim.")


def sdk_tool(name: str):
    """Wrap one of our functions as an in-process MCP tool. A failure is returned with is_error, not raised."""
    from claude_agent_sdk import tool

    definition = TOOLBOX[name][0]

    @tool(name, definition["description"], definition["input_schema"])
    async def run(args: dict) -> dict:
        result = call_tool(name, args, allowed=[name])
        return {"content": [{"type": "text", "text": result["content"]}], "is_error": result["is_error"]}

    return run


async def coordinator_only_delegates(hook_input, _tool_use_id, _context) -> dict:
    """Refuse a research tool call that comes from the coordinator.

    The research tools belong to the session, so the coordinator could
    call them too. agent_id is only present inside a subagent: without it
    the call comes from the coordinator, and it is refused.
    """
    if hook_input.get("agent_id"):
        return {}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "Research is done by subagents: use the Agent tool."}}


# The whole team as Agent SDK options: one AgentDefinition per subagent, each with its own tools.
# Called as query(prompt=question, options=build_options()) in ask() below. In Claude Code the same
# team is the files in .claude/agents/, or a session's claude --agents '{...}' JSON.
def build_options():
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher, create_sdk_mcp_server

    # Here is the restriction: each subagent gets only the tools in its own list.
    agents = {}
    for who in TEAM.values():
        # full_name() gives each tool its MCP name; the report writer, with no tools, is also denied every MCP tool.
        agents[who.name] = AgentDefinition(description=who.description, prompt=who.prompt,
                                           tools=[full_name(t) for t in who.tools],
                                           disallowedTools=None if who.tools else ["mcp__*"])  # the writer: none

    return ClaudeAgentOptions(
        model=MODEL,
        system_prompt=SYSTEM,
        tools=["Agent"],  # the only built-in tool in this session: no Bash, no files
        # allowed_tools pre-approves calls, it doesn't restrict them. Older versions call Agent "Task".
        allowed_tools=["Agent", *(full_name(name) for name in TOOLBOX)],
        # A "fork" would copy the whole conversation and get every research tool, so this team never starts one.
        disallowed_tools=["Agent(fork)"],
        permission_mode="dontAsk",  # anything not pre-approved is refused; nobody is there to ask
        mcp_servers={SERVER: create_sdk_mcp_server(SERVER, tools=[sdk_tool(name) for name in TOOLBOX])},
        agents=agents,
        # If the hook itself crashes, on_failure="block" stops the call. The default would let it through.
        hooks={"PreToolUse": [HookMatcher(matcher=f"mcp__{SERVER}__.*", hooks=[coordinator_only_delegates],
                                          on_failure="block")]},
        setting_sources=[],  # don't load this computer's settings, or this project's CLAUDE.md and .claude/
        env={"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1",  # subagents don't start subagents of their own
             "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",  # the coordinator waits for their reports
             # No general-purpose, Explore or Plan: they'd get every research tool. Agent calls must name a team agent.
             "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1"},
        max_turns=20,
        max_budget_usd=3.0,
    )


async def ask(question: str) -> None:
    from claude_agent_sdk import AssistantMessage, ResultMessage, ToolUseBlock, query

    async for message in query(prompt=question, options=build_options()):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    who = "  subagent" if message.parent_tool_use_id else "coordinator"
                    what = block.input.get("subagent_type") or json.dumps(block.input, ensure_ascii=False)
                    print(f"{who} -> {block.name}: {what}")
        elif isinstance(message, ResultMessage):
            print(f"\n{message.result or message.subtype}\n")
            print(f"{message.num_turns} turns, ${message.total_cost_usd or 0:.2f}")


def main() -> None:
    if LIVE:
        import asyncio

        from claude_agent_sdk import ClaudeSDKError

        require_key()
        try:
            asyncio.run(ask(QUESTION))
        except ClaudeSDKError as exc:  # e.g. max_turns or the budget reached: the SDK raises after the error result
            print(f"[stopped early: {exc}]")
        return
    print("coordinator: Agent")
    for who in TEAM.values():
        print(f"{who.name}: {', '.join(full_name(t) for t in who.tools) or 'no tools'}")


if __name__ == "__main__":
    main()
