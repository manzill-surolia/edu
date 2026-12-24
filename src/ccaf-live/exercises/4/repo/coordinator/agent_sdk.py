"""
Runs the same team on the Claude Agent SDK.

The SDK supplies the Agent tool, the loops and a fresh context per subagent.
You bring the definitions:
  - the coordinator's prompt from delegate.py,
  - the subagents from subagents/, the tools from sources/.

Run:
  python -m coordinator.agent_sdk          prints what the SDK is given,
                                           no key needed
  python -m coordinator.agent_sdk --live   real Claude runs the team
"""

from __future__ import annotations

import json

from claude_env import LIVE, MODEL, require_key
from coordinator.delegate import ALLOWED_TOOLS, PROMPT
from sources.tools import TOOLS, run_tool
from subagents.team import AGENTS

SDK_NAMES = {name: f"mcp__research__{name}" for name in TOOLS}  # an MCP tool is called mcp__<server>__<tool>
# allowed_tools means "don't ask for permission".
# The subagents' tools are here too: listing a tool in AgentDefinition
# gives it to the subagent but doesn't approve it.
ALLOWED = [*ALLOWED_TOOLS, *SDK_NAMES.values()]


async def subagents_only(event, tool_use_id, context) -> dict:
    """PreToolUse hook on the research tools. The coordinator sees them too, because the server belongs to the
    whole session. Keep it to delegating: agent_id is only there when the call comes from a subagent."""
    if event.get("agent_id"):
        return {}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "Delegate this to a subagent with the Agent tool."}}


def build_options():
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, HookMatcher, create_sdk_mcp_server, tool

    def as_sdk_tool(name: str):
        """Wrap one tool from sources/tools.py. A failure goes back as an error result, not an exception."""
        async def handler(args: dict) -> dict:
            try:
                return {"content": [{"type": "text", "text": json.dumps(run_tool(name, args))}]}
            except LookupError as exc:
                return {"content": [{"type": "text", "text": str(exc)}], "is_error": True}
        return tool(name, TOOLS[name]["description"], TOOLS[name]["input_schema"])(handler)

    # Each subagent in AGENTS becomes an AgentDefinition; SDK_NAMES turns its tool names into the MCP names the SDK knows.
    agents = {}
    for agent_name, agent in AGENTS.items():
        agents[agent_name] = AgentDefinition(description=agent["description"], prompt=agent["prompt"],
                                             tools=[SDK_NAMES[t] for t in agent["tools"]])

    return ClaudeAgentOptions(
        model=MODEL, system_prompt=PROMPT, max_turns=20,
        tools=ALLOWED_TOOLS,  # Agent is the only built-in tool: no Bash, no Write
        allowed_tools=ALLOWED,
        # "fork" would copy the whole conversation into the subagent;
        # here every subagent starts with a fresh context.
        disallowed_tools=["Agent(fork)"],
        agents=agents,
        mcp_servers={"research": create_sdk_mcp_server("research", tools=[as_sdk_tool(name) for name in TOOLS])},
        hooks={"PreToolUse": [HookMatcher(matcher="mcp__research__.*", hooks=[subagents_only])]},
        setting_sources=[])  # don't load your own CLAUDE.md and settings into the example


async def ask(question: str) -> str:
    """Give the team one question and return the coordinator's answer."""
    from claude_agent_sdk import AssistantMessage, ResultError, ResultMessage, ToolUseBlock, query

    answer = "[no result]"
    try:
        async for message in query(prompt=question, options=build_options()):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, ToolUseBlock) and block.name in ("Agent", "Task"):
                        brief = block.input
                        print(f"coordinator -> {brief.get('subagent_type')}: {brief.get('description')}")
            elif isinstance(message, ResultMessage):
                answer = message.result or f"[stopped: {message.subtype}]"
    except ResultError as exc:  # the run ended in an error, for example a refused API request
        answer = f"[stopped: {exc}]"
    return answer


def main() -> None:
    from demo.delegate_replies import QUESTION

    print("allowed without asking:", *ALLOWED, sep="\n  ")
    for name, agent in AGENTS.items():
        print(f"subagent {name}: {', '.join(SDK_NAMES[t] for t in agent['tools']) or 'no tools'}")
    print("hook: PreToolUse denies the research tools to the coordinator itself")
    if LIVE:
        import asyncio

        require_key()
        print(f"question: {QUESTION}\nanswer: {asyncio.run(ask(QUESTION))}")


if __name__ == "__main__":
    main()
