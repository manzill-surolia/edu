"""
The same team in the Claude Agent SDK, which runs the subagents for you.

  python -m subagents.sdk_team          prints the definitions, no key
  python -m subagents.sdk_team --live   real Claude writes the note
                                        (claude-agent-sdk, key in .env)

You bring the definitions, the prompt and the tools. The SDK:
  - keeps every subagent's history apart, with its definition's tools;
  - sends its last message back.
Two checks are not in here; in the SDK each is a PreToolUse hook (hooks/):
  - the writer's prompt holds every finding;
  - the coordinator leaves the look-ups to its subagents
    (a server's tools belong to the whole session; only the prompt says so).
"""

from __future__ import annotations

from backend import store
from claude_env import LIVE, MODEL, require_key
from subagents.approval_note import SYSTEM, request_for
from subagents.definitions import NOTE_TEAM
from tools import claim_tools, note_tools
from tools.claim_tools import fail, ok

CLAIM_ID = "CL-303"
SERVER = "desk"  # our tools run inside this program, as an MCP server of this name
TOOLS = note_tools.NOTE_TOOLS | {t["name"]: t for t in note_tools.coordinator_tools(NOTE_TEAM) if t["name"] != "Agent"}


def full_name(tool: str) -> str:
    """A tool's name in the SDK, for example mcp__desk__read_shop."""
    return f"mcp__{SERVER}__{tool}"


USED = sorted({t for who in NOTE_TEAM.values() for t in who.tools} | {"hand_to_person"})
ALLOWED = ["Agent", *(full_name(t) for t in USED)]  # "Task" until Claude Code 2.1.63


def run_tool(name: str, args: dict) -> dict:
    """The tools of the scripted version. Filing a note and calling a person are always about this one claim."""
    if name == "hand_to_person":
        return claim_tools.call_tool(name, {**args, "claim_id": CLAIM_ID})
    if name != "file_note":
        return note_tools.call_tool(name, args)
    try:
        return ok(store.file_note(CLAIM_ID, args["points"]))
    except (KeyError, TypeError, ValueError) as problem:
        return fail(f"the note was not filed: {problem}")


def build_options():
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, create_sdk_mcp_server, tool

    def as_sdk_tool(name: str):
        async def handler(args: dict) -> dict:
            result = run_tool(name, args)
            return {"content": result["content"], "is_error": result["isError"]}
        return tool(name, TOOLS[name]["description"], TOOLS[name]["input_schema"])(handler)

    # One AgentDefinition per member of NOTE_TEAM, its tools under their full_name(). Leave `tools` out of one,
    # and that subagent gets every tool a subagent can have.
    agents = {}
    for who in NOTE_TEAM.values():
        their_tools = [full_name(t) for t in who.tools]
        agents[who.name] = AgentDefinition(description=who.description, prompt=who.prompt, tools=their_tools)

    return ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, max_turns=20, max_budget_usd=3.0,
        agents=agents,  # the definitions
        tools=["Agent"],  # the only built-in tool in this run. Without it no subagent could start
        allowed_tools=ALLOWED,  # approved in advance. This list restricts nobody; `tools` in each definition does
        disallowed_tools=["Agent(fork)"],  # a fork is the one subagent that copies the coordinator's history
        permission_mode="dontAsk",  # nobody is there to ask, so what isn't approved is refused
        mcp_servers={SERVER: create_sdk_mcp_server(SERVER, tools=[as_sdk_tool(name) for name in USED])},
        setting_sources=[],  # none of your own Claude Code settings, and no CLAUDE.md
        env={"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1",  # a subagent starts no subagents of its own
             "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",  # the coordinator waits for what they send back
             "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1"})  # only our four, no general-purpose subagent


async def write_note() -> None:
    from claude_agent_sdk import AssistantMessage, ResultMessage, ToolUseBlock, query

    async for message in query(prompt=request_for(CLAIM_ID), options=build_options()):
        if isinstance(message, AssistantMessage):
            for block in (b for b in message.content if isinstance(b, ToolUseBlock)):
                who = "  a subagent" if message.parent_tool_use_id else "the coordinator"
                print(f"{who} calls {block.name} {block.input.get('subagent_type', '')}")
        elif isinstance(message, ResultMessage):
            print(f"answer: {message.result or message.subtype}")


def main() -> None:
    if not LIVE:
        print(f"the coordinator\n  tools: Agent\n  allowed_tools: {', '.join(ALLOWED)}")
        for who in NOTE_TEAM.values():
            print(f"{who.name}\n  description: {who.description}\n  tools: {', '.join(full_name(t) for t in who.tools)}")
        return
    import asyncio

    from claude_agent_sdk import ClaudeSDKError

    require_key()
    store.reset()
    try:
        asyncio.run(write_note())
    except ClaudeSDKError as problem:  # for example the budget or the turn limit
        print(f"[stopped early: {problem}]")
    for point in store.NOTES.get(CLAIM_ID, {}).get("points", []):
        print(f"- {point['text']}\n  {point.get('source') or 'NO SOURCE'}, {point.get('date') or 'no date'}")
    if CLAIM_ID not in store.NOTES:
        print(f"no note; the claim: {store.outcome(CLAIM_ID)}")


if __name__ == "__main__":
    main()
