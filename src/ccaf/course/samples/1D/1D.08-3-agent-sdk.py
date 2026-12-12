"""1D.08 · Hook Lifecycle Events (Claude Agent SDK)

The same guard written for the Claude Agent SDK. Here hooks are async Python
callbacks rather than shell commands. They get the same event fields and return
the same JSON shape. The Python SDK takes PreToolUse, PostToolUse,
PostToolUseFailure, UserPromptSubmit, Stop, SubagentStart, SubagentStop,
PreCompact, PermissionRequest and Notification. SessionStart and SessionEnd
hooks work only from settings files.

Run: pip install claude-agent-sdk, then set ANTHROPIC_API_KEY.
"""

# Standard library: asyncio runs the async client, re spots dangerous commands.
import asyncio
import os  # lists the working folder at the end
import re
import tempfile  # a throwaway working folder for the demo

# The Claude Agent SDK: the client, its options, hook matchers and message types.
from claude_agent_sdk import (
    AssistantMessage,  # a turn from Claude
    ClaudeAgentOptions,  # tools, working folder and hooks
    ClaudeSDKClient,  # runs the agent session
    HookMatcher,  # which tools a hook applies to
    ResultMessage,  # the end-of-run summary: turns and cost
    TextBlock,  # text inside an assistant turn
)

# The same policy as the command hook: destructive commands and protected paths.
DANGEROUS = re.compile(r"rm\s+-rf\s+/|git\s+push\s.*--force|drop\s+table", re.I)
PROTECTED = (".env", "secrets/")  # Write/Edit on these paths is denied
audit: list[str] = []  # PostToolUse adds one line per tool call


# Builds the PreToolUse "deny" answer: the same JSON shape the command hook prints.
def deny(event: dict, reason: str) -> dict:
    return {"hookSpecificOutput": {
        "hookEventName": event["hook_event_name"],
        "permissionDecision": "deny",  # the tool call doesn't run
        "permissionDecisionReason": reason,  # Claude reads this and won't retry
    }}


# PreToolUse: runs before the tool and can block it.
# Like step 6 in 1D.08-2-guard.py, as an async callback: refuse destructive commands.
async def guard_bash(event, tool_use_id, context):
    if DANGEROUS.search(event["tool_input"].get("command", "")):
        return deny(event, "Destructive command blocked by policy.")
    return {}  # an empty dict allows the call


# Also PreToolUse, for Write and Edit: refuse changes to protected paths.
async def guard_files(event, tool_use_id, context):
    path = event["tool_input"].get("file_path", "").replace("\\", "/")  # Windows paths too
    if any(p in path for p in PROTECTED):
        return deny(event, f"{path} is protected. Ask a human to change it.")
    return {}  # not protected: allow


# PostToolUse: runs after the tool. tool_use_id ties it back to the PreToolUse.
# It can't undo the call, so it only records it in the audit list.
async def record(event, tool_use_id, context):
    audit.append(f"{event['tool_name']} {event['tool_input']}")
    return {}


# Runs one agent session with the hooks attached, then shows what they did.
async def main() -> None:
    workdir = tempfile.mkdtemp()  # keep the demo away from real files
    # Hooks are registered in code here: event -> matchers -> callbacks.
    options = ClaudeAgentOptions(
        cwd=workdir,  # the agent works only in the throwaway folder
        allowed_tools=["Read", "Write", "Bash"],
        hooks={
            "PreToolUse": [
                HookMatcher(matcher="Bash", hooks=[guard_bash]),  # shell commands
                HookMatcher(matcher="Write|Edit", hooks=[guard_files]),  # file changes
            ],
            "PostToolUse": [HookMatcher(hooks=[record])],  # no matcher: every tool
        },
    )
    # A task with one allowed step (notes.txt) and one the hook must deny (.env).
    async with ClaudeSDKClient(options=options) as client:
        await client.query("Create notes.txt saying hello, then create .env "
                           "containing DEBUG=1.")
        # Stream the run: print Claude's text, then the turn count and the cost.
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):  # a turn from Claude
                for block in message.content:
                    if isinstance(block, TextBlock):
                        print(f"Claude: {block.text}")  # what Claude said
            elif isinstance(message, ResultMessage):  # the run is over
                print(f"Done: {message.num_turns} turns, ${message.total_cost_usd}")

    # The audit list from PostToolUse, and the files that actually exist.
    print("Audit:", *audit, sep="\n  ")
    print("Files:", sorted(os.listdir(workdir)))  # notes.txt only, no .env


# Run the async demo.
if __name__ == "__main__":
    asyncio.run(main())
