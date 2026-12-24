"""
The same agent on the Claude Agent SDK, with the three tools from the MCP server.

  python -m agent.sdk_agent --live                                        the case study's question
  python -m agent.sdk_agent --live "Which files use the config module?"   your own question about codebase/teamcal

You bring the prompt and the options. The SDK runs the loop, starts the server that .mcp.json registers, and gets the
three descriptions from that server. So this agent has the AFTER words. agent/explore.py is the one that compares.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from agent.loop import SYSTEM
from claude_env import LIVE, MODEL, require_key

PROJECT = Path(__file__).resolve().parents[1]


def options():
    from claude_agent_sdk import ClaudeAgentOptions

    return ClaudeAgentOptions(
        model=MODEL, system_prompt=SYSTEM, max_turns=12, cwd=PROJECT,
        tools=[], setting_sources=[],  # no built-in tools, and none of your own Claude Code settings
        mcp_servers=PROJECT / ".mcp.json", env={"SEARCH_PYTHON": sys.executable},  # start it with this Python
        allowed_tools=["mcp__code-search__*"])  # the three search tools only read, so they run without asking


async def ask(question: str) -> str:
    from claude_agent_sdk import AssistantMessage, ResultError, ResultMessage, ToolUseBlock, query

    answer = "[no result]"
    try:
        async for message in query(prompt=question, options=options()):
            if isinstance(message, AssistantMessage):
                for block in (b for b in message.content if isinstance(b, ToolUseBlock)):
                    print(f"called: {block.name}({json.dumps(block.input)})")
            elif isinstance(message, ResultMessage):
                answer = message.result or f"[no answer: {message.stop_reason}]"
    except ResultError as problem:  # the run ended in an error, for example a refused API request
        answer = f"[stopped: {problem}]"
    return answer


def main() -> None:
    from agent.explore import QUESTIONS

    if not LIVE:
        sys.exit("This one always runs a real agent. Add --live (it uses the key in .env).")
    require_key()
    import asyncio

    words = [word for word in sys.argv[1:] if word != "--live"]
    question = " ".join(words) or QUESTIONS[0]["question"]
    print(f'question: "{question}"')  # first, because ask() prints each call as it happens
    print(f"answer: {asyncio.run(ask(question))}")


if __name__ == "__main__":
    main()
