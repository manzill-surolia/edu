"""
Topic 2.11 · Claude Code SDK — programmatic session control
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - The Claude Agent SDK (formerly "Claude Code SDK") runs Claude Code as a library from
    Python or TypeScript: the same agent loop, tools, permissions, hooks and sessions.
  - query() for one-shot tasks; ClaudeSDKClient for multi-turn sessions you control
    (send, receive, interrupt).
  - ClaudeAgentOptions: allowed_tools, permission_mode, system_prompt, cwd, max_turns,
    mcp_servers, agents (subagents), resume / fork_session.
  - Session control: every run has a session_id; resume continues it later, even from
    another process.
  - Agent SDK vs. Messages API: choose the SDK when you want Claude Code's built-in tools
    and harness; choose the Messages API (or its Tool Runner) when you own the loop.

KEY IDEAS
  - Permissions matter more in code than in the terminal: nobody is there to click
    "allow". List exactly the tools the job needs in allowed_tools and pick a
    permission_mode; anything else should be denied, not asked.
  - system_prompt={"type": "preset", "preset": "claude_code", "append": "..."} keeps
    Claude Code's own instructions and adds yours. A plain string REPLACES them.
  - max_turns caps runaway loops; the ResultMessage tells you turns, cost and whether the
    run ended in success or an error subtype.
  - Distractor: "Store the conversation yourself and resend it every call." The SDK saves
    sessions; pass resume=session_id.
  - Distractor: "Use the Agent SDK to call one classification prompt." Overkill: a single
    Messages API call is simpler and cheaper.

RUN
  python sdk_session.py --offline     prints the walkthrough, no SDK or key needed
  python sdk_session.py               needs: pip install claude-agent-sdk, Claude Code, a login
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

# Team context appended to Claude Code's own system prompt (not replacing it).
TEAM_CONTEXT = "You are helping the Acme billing team. Answer in at most three sentences."

# A tiny throwaway project, so the demo never touches real files.
FILES = {
    "billing.py": "def invoice_total(lines, tax):\n    return round(sum(l['qty'] * l['price'] for l in lines) * (1 + tax), 2)\n",
    "refunds.py": "def refund(amount):\n    assert amount > 0\n    return -amount\n",
}


def make_options(cwd: str, **extra):
    """Build ClaudeAgentOptions for a read-only, non-interactive session.

    allowed_tools  pre-approves exactly these tools.
    permission_mode "dontAsk": anything not pre-approved is denied instead of prompting,
                   which is what you want when no human is watching.
    max_turns      a hard cap on agent-loop iterations per prompt.
    """
    from claude_agent_sdk import ClaudeAgentOptions  # imported here so --offline needs no SDK

    return ClaudeAgentOptions(
        cwd=cwd,
        system_prompt={"type": "preset", "preset": "claude_code", "append": TEAM_CONTEXT},
        allowed_tools=["Read", "Glob", "Grep"],
        permission_mode="dontAsk",
        max_turns=6,
        **extra,
    )


async def print_stream(messages):
    """Print each streamed message and return the final ResultMessage.

    The stream carries: a SystemMessage (subtype "init", with the session id), then
    AssistantMessages (text and tool calls), then one ResultMessage that ends the turn.
    """
    from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock, ToolUseBlock

    result = None
    async for m in messages:
        if isinstance(m, AssistantMessage):
            for block in m.content:
                if isinstance(block, ToolUseBlock):
                    print(f"  [tool] {block.name} {block.input}")
                elif isinstance(block, TextBlock):
                    print(f"  Claude: {block.text.strip()}")
        elif isinstance(m, ResultMessage):
            print(f"  [result] {m.subtype} · session {m.session_id[:8]} · ${m.total_cost_usd or 0:.4f}")
            result = m
    return result


async def one_shot(root: str):
    """query(): one prompt in, a stream of messages out. Good for scripts and CI."""
    from claude_agent_sdk import query

    print("1. One-shot query()")
    return await print_stream(query(prompt="What does billing.py compute?", options=make_options(root)))


async def multi_turn(root: str):
    """ClaudeSDKClient: one live session, several prompts, context carried between them."""
    from claude_agent_sdk import ClaudeSDKClient

    print("\n2. Multi-turn with ClaudeSDKClient")
    async with ClaudeSDKClient(options=make_options(root)) as client:
        await client.query("Read refunds.py. What happens with a zero amount?")
        await print_stream(client.receive_response())
        # Same client: Claude still knows which file we were discussing.
        await client.query("Suggest a safer check, in one line of code.")
        return await print_stream(client.receive_response())


async def resume_later(root: str, session_id: str):
    """resume=session_id: continue a saved session from a fresh query (or another process)."""
    from claude_agent_sdk import query

    print("\n3. Resume the first session later")
    await print_stream(query(prompt="Which file did I ask about first?", options=make_options(root, resume=session_id)))


async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        for name, body in FILES.items():
            (Path(tmp) / name).write_text(body)
        first = await one_shot(tmp)
        await multi_turn(tmp)
        if first is not None:
            await resume_later(tmp, first.session_id)


def offline() -> None:
    """Explain the run without calling anything."""
    print(__doc__.split("RUN")[0])
    print("Walkthrough of main():")
    print("  1. query(prompt, options)            -> stream: init, tool calls, text, ResultMessage(session_id, cost)")
    print("  2. ClaudeSDKClient: query + receive_response, twice -> second answer uses the first's context")
    print("  3. query(..., options(resume=id))    -> continues session 1 from a fresh call")


if __name__ == "__main__":
    if "--offline" in sys.argv:
        offline()
    else:
        asyncio.run(main())
