"""1D.08 · Hook Lifecycle Events

Problem: The rules for a Claude Code session (house rules Claude should know, no
API keys pasted into prompts, no destructive commands, no edits to .env or
secrets, and tests run before finishing) usually live only in prompts, which
Claude can miss. Nothing then stops a dangerous call before it runs, or a
session that ends with untested edits.

Solution: One Claude Code command hook that handles five lifecycle events. Save
it as .claude/hooks/guard.py; 1D.08-1-settings.json registers it for each event.
Claude Code pipes the event to stdin as JSON, and the hook answers with an exit
code, plus optional JSON on stdout: exit 0 carries on (any stdout JSON is read
for decisions), exit 2 blocks and stderr is the reason Claude sees, and any other
non-zero exit means the hook failed, so Claude Code logs it and carries on.

Flow:
  Each event:   read the event JSON from stdin -> pick its handler -> exit code + JSON back
  Before work:  SessionStart adds house rules -> UserPromptSubmit blocks API keys
  Around tools: PreToolUse denies risky calls -> PostToolUse records edits and tests
  At the end:   Stop finds untested edits -> exit 2 keeps Claude working

Run: echo '{"hook_event_name": "PreToolUse", "session_id": "t", "cwd": ".",
  "tool_name": "Bash", "tool_input": {"command": "rm -rf /"}}' | python guard.py
"""

# Standard library only: json reads the event and writes decisions, re spots risky text.
import json
import re
import sys  # stdin, stderr and the exit code
from pathlib import Path  # the per-session state file

# What the guard looks for: destructive shell commands, protected paths, API keys.
DANGEROUS = re.compile(r"rm\s+-rf\s+/|git\s+push\s.*--force|drop\s+table", re.I)
PROTECTED = (".env", "secrets/")  # Write/Edit on these paths is denied
API_KEY = re.compile(r"sk-ant-[\w-]{10,}")  # an Anthropic API key


# ---------------------------------------------------------------- session state
# Each hook run is a new process, so anything one event must tell a later one is
# kept in a small JSON file per session.
def state_path(event: dict) -> Path:
    """Per-session state, so PostToolUse and Stop can share what they saw."""
    path = Path(event["cwd"]) / ".claude" / f"hook-state-{event['session_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)  # make .claude/ if it's missing
    return path


# Reads this session's state, or an empty dict on the first event.
def load(event: dict) -> dict:
    path = state_path(event)
    return json.loads(path.read_text()) if path.exists() else {}


# Writes this session's state back, for the next event to read.
def save(event: dict, state: dict) -> None:
    state_path(event).write_text(json.dumps(state))


# ---------------------------------------------------------------- handlers
# Step 4: SessionStart, once when a session starts or resumes.
def session_start(event: dict) -> int:
    # On SessionStart, plain stdout is added to Claude's context.
    print("House rules: refunds over $500 need a human. Run pytest before finishing.")
    return 0


# Step 5: UserPromptSubmit runs before the prompt reaches Claude, so it can stop a leak.
def user_prompt_submit(event: dict) -> int:
    if API_KEY.search(event.get("prompt", "")):  # an API key pasted into the prompt
        print("Blocked: the prompt contains an API key. Remove it and resend.",
              file=sys.stderr)  # with exit 2, stderr explains the block
        return 2  # the prompt never reaches Claude
    return 0


# Step 6: PreToolUse runs before a Bash, Write or Edit call, and can deny it.
def pre_tool_use(event: dict) -> int:
    tool, args = event["tool_name"], event["tool_input"]
    path = args.get("file_path", "").replace("\\", "/")  # Windows paths too
    reason = None  # stays None if the call is fine
    # A destructive shell command, or a write to a protected path, is denied.
    if tool == "Bash" and DANGEROUS.search(args.get("command", "")):
        reason = "Destructive command blocked by policy."  # rm -rf /, force push, ...
    elif tool in ("Write", "Edit") and any(p in path for p in PROTECTED):
        reason = f"{path} is protected. Ask a human to change it."
    if reason:
        # The JSON form of a block. The reason goes to Claude so it won't retry.
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",  # the call doesn't run
            "permissionDecisionReason": reason,
        }}))
    return 0  # exit 0: Claude Code reads any JSON on stdout


# Step 7: PostToolUse runs after a Bash, Write or Edit call, and records what happened.
def post_tool_use(event: dict) -> int:
    # The tool has already run. This hook can only record it and add context.
    state = load(event)
    tool, args = event["tool_name"], event["tool_input"]
    # An edit means the tests are out of date, so tell Claude.
    if tool in ("Write", "Edit"):
        state.update(edited=True, tested=False)  # the Stop hook checks these flags
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",  # extra context for this event
            "additionalContext": "A file changed. Run pytest before you finish.",
        }}))
    # A pytest run means the edits are now tested.
    elif tool == "Bash" and "pytest" in args.get("command", ""):
        state["tested"] = True
    save(event, state)  # for the Stop hook to read
    return 0


# Steps 8-9: Stop runs when Claude wants to finish, and can send it back to work.
def stop(event: dict) -> int:
    state = load(event)
    # stop_hook_active means Claude is already continuing because of this
    # hook. Let it stop this time, or the hook could loop forever.
    if event.get("stop_hook_active"):
        return 0
    # Step 8: files were edited since the last pytest run.
    if state.get("edited") and not state.get("tested"):
        print("Files changed but pytest hasn't run since. Run it, then finish.",
              file=sys.stderr)  # the reason Claude reads
        return 2  # Step 9: Claude keeps working instead of stopping
    return 0  # nothing untested: let Claude stop


# ---------------------------------------------------------------- dispatch
# Event name -> handler. 1D.08-1-settings.json sends all five events to this file.
HANDLERS = {
    "SessionStart": session_start,  # step 4
    "UserPromptSubmit": user_prompt_submit,  # step 5
    "PreToolUse": pre_tool_use,  # step 6
    "PostToolUse": post_tool_use,  # step 7
    "Stop": stop,  # steps 8-9
}

# Claude Code runs this file once per event.
if __name__ == "__main__":
    event = json.load(sys.stdin)  # Step 1: the event arrives as JSON on stdin
    handler = HANDLERS.get(event["hook_event_name"])  # Step 2: pick its handler
    sys.exit(handler(event) if handler else 0)  # Step 3: exit code (JSON already printed)
