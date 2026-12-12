"""3D.02 · The Claude Agent SDK — Session Control

Problem: Your code needs Claude Code's ready-made agent loop (files, shell,
edits, permissions, hooks, subagents) and control over the conversation: keep
context across prompts, stop a turn that runs too long, pick the work up
later from another process, or try an alternative without losing the
original. The Messages API (the anthropic package) suits one model call, or
your own tools and loop, but then all of this is yours to build.

Solution: The Agent SDK runs Claude Code as a library: the same agent loop,
built-in tools, permissions, hooks and sessions, driven from your code. A
session is a saved conversation with an ID, and the SDK lets you control its
life cycle. This script creates a session with ClaudeSDKClient, adds team
context to Claude Code's system prompt, streams and continues it, interrupts
a long task, resumes it from a fresh query(), forks it into a branch with its
own ID, then lists, reads and deletes the saved sessions.

Flow:
  One client: create session with context -> stream a turn -> continue it -> interrupt a long task
  Later:      resume by session_id -> fork with a new ID -> inspect, then delete

The life cycle, operation by operation:
  create    start a ClaudeSDKClient; the init message carries the session_id
  inject    add your own context to Claude Code's system prompt (preset +
            append) without losing its built-in instructions
  stream    read each message as it arrives, including tool calls
  continue  send more prompts to the same client; context carries over
  interrupt stop the current turn mid-task with client.interrupt()
  resume    pick the conversation up later, even from another process, with
            ClaudeAgentOptions(resume=session_id)
  fork      branch it: resume with fork_session=True to get a new ID and leave
            the original untouched
  inspect   list_sessions() and get_session_messages() read saved sessions;
            delete_session() removes one

Run: pip install claude-agent-sdk, then log in to Claude Code
     (or set ANTHROPIC_API_KEY).
"""

# Standard library: asyncio runs the async SDK, dataclasses copies the options
# with one change, tempfile and Path give a throwaway project.
import asyncio
import dataclasses  # replace() copies the options with a field changed
import tempfile
from pathlib import Path

# The Claude Agent SDK: a client for multi-turn sessions, one-shot query(), the
# message and block types in the stream, and the saved-session helpers.
from claude_agent_sdk import (
    AssistantMessage,  # one turn of Claude's output
    ClaudeAgentOptions,  # everything about how the session runs
    ClaudeSDKClient,  # a live, multi-turn session
    ResultMessage,  # the end of a turn: outcome, session id, cost
    SystemMessage,  # includes the init message with the session id
    TextBlock,  # Claude's text
    ToolUseBlock,  # a tool call
    delete_session,  # removes a saved session
    get_session_messages,  # reads a saved session's messages
    list_sessions,  # finds the saved sessions for a directory
    query,  # one prompt, streamed; used here to resume and fork
)

# Team context, appended to Claude Code's own system prompt.
CONTEXT = ("You are helping the Acme billing team. The release freeze starts on "
           "Friday. Answer in at most two sentences.")
# A two-file project for the session to read.
FILES = {
    "billing.py": "def invoice_total(lines, tax_rate):\n"  # the file Claude is asked about
                  "    subtotal = sum(l['qty'] * l['price'] for l in lines)\n"
                  "    return round(subtotal * (1 + tax_rate), 2)\n",
    "refunds.py": "def refund(amount, reason):\n    assert amount > 0\n"  # the second file
                  "    return {'amount': -amount, 'reason': reason}\n",
}


# Step 2: prints each message as it arrives, and returns the turn's result,
# which carries the session_id.
async def show(messages) -> ResultMessage | None:
    """Print a turn as it streams: init, tool calls, Claude's text, result."""
    result = None
    async for m in messages:
        if isinstance(m, SystemMessage) and m.subtype == "init":
            print(f"  [init] session {m.data['session_id'][:8]}")  # a session's ID
        elif isinstance(m, AssistantMessage):  # Claude's turn: tool calls and text
            for block in m.content:
                if isinstance(block, ToolUseBlock):
                    target = block.input.get("file_path") or block.input.get("pattern")
                    print(f"  [tool] {block.name} {Path(target or '').name}")  # tool, file
                elif isinstance(block, TextBlock):
                    print(f"  Claude: {block.text.strip()}")
        elif isinstance(m, ResultMessage):  # the turn is over
            print(f"  [result] {m.subtype}, session {m.session_id[:8]}, "
                  f"${m.total_cost_usd or 0:.4f}")
            result = m  # kept for its session_id
    return result


# Runs the five demos in order, in a throwaway project with read-only tools.
async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()  # deleted when the demo ends
        for name, body in FILES.items():
            (root / name).write_text(body)
        # The options every demo shares. The claude_code preset keeps Claude
        # Code's own system prompt, and append adds CONTEXT after it.
        options = ClaudeAgentOptions(
            cwd=str(root),  # the session works in the throwaway project
            system_prompt={"type": "preset", "preset": "claude_code",
                           "append": CONTEXT},  # inject: team context, built-ins kept
            tools=["Read", "Glob", "Grep"],  # read-only tools...
            allowed_tools=["Read", "Glob", "Grep"],  # ...that run without asking
            permission_mode="dontAsk",  # anything else is denied, not asked
            strict_mcp_config=True,  # no MCP servers
            max_turns=6,  # a cap for each prompt
        )

        print("1. Create, stream and continue one session")
        # Step 1: opening a client with these options creates the session.
        async with ClaudeSDKClient(options=options) as client:
            await client.query("What does billing.py do?")
            first = await show(client.receive_response())  # Step 2: stream the turn
            # Step 3: same client, so the second question keeps the first's context.
            await client.query("Is it safe to change before the freeze?")
            await show(client.receive_response())

            print("\n2. Interrupt a long task at its first tool call")
            await client.query("Read every file here and review each in detail.")
            # Step 4: watch the raw stream and interrupt at the first tool call.
            async for m in client.receive_messages():
                if isinstance(m, AssistantMessage) and any(
                        isinstance(b, ToolUseBlock) for b in m.content):
                    await client.interrupt()  # stops the current turn
                    print("  [interrupted after the first tool call]")
                if isinstance(m, ResultMessage):  # an interrupted turn still ends here
                    print(f"  [result] {m.subtype}")
                    break
        session = first.session_id  # the ID to resume and fork

        print("\n3. Resume the session later, from a fresh client")
        # Step 5: a fresh query() with resume=session loads the saved
        # conversation, as another process could later, so Claude remembers it.
        resumed = dataclasses.replace(options, resume=session)
        await show(query(prompt="What was the first file I asked about?",
                         options=resumed))

        print("\n4. Fork it: a new branch with its own ID")
        # Step 6: fork_session=True resumes into a copy with a new ID and leaves
        # the original session untouched.
        forked = dataclasses.replace(options, resume=session, fork_session=True)
        branch = await show(query(prompt="Suppose the freeze moved to Monday. "
                                  "Does your advice change?", options=forked))

        print("\n5. Inspect, then clean up the saved sessions")
        # Step 7: list this directory's saved sessions, count each one's messages,
        # then delete the original and the fork.
        for info in list_sessions(directory=str(root)):
            count = len(get_session_messages(info.session_id, directory=str(root)))
            print(f"  {info.session_id[:8]}  {count:>2} messages  {info.summary[:50]}")
        for sid in {session, branch.session_id}:  # the original and the fork
            delete_session(sid, directory=str(root))


# Run the demos when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
