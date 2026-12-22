"""
Topic 2.9 · Hooks — lifecycle events, implementation, and exit code conventions
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Hooks are shell commands Claude Code runs at fixed lifecycle events, configured in
    settings.json under "hooks". Events: SessionStart, UserPromptSubmit, PreToolUse,
    PostToolUse, Notification, Stop, SubagentStop, PreCompact, SessionEnd.
  - PreToolUse / PostToolUse take a "matcher" (regex on the tool name, e.g. "Bash|Edit").
  - The hook gets the event as JSON on stdin (session_id, hook_event_name, tool_name,
    tool_input, cwd, ...).
  - Exit codes: 0 = success (carry on); 2 = BLOCKING error, the stderr text is fed back to
    Claude (for PreToolUse the tool call is blocked); any other non-zero = non-blocking
    error, shown to the user, execution continues.
  - Hooks are deterministic enforcement: they run every time, unlike CLAUDE.md guidance.

KEY IDEAS
  - Exit 2 + a clear stderr message is the simplest way to block AND tell Claude why, so it
    can choose a safer approach. Exit 1 does NOT block: a common wrong answer.
  - Instead of exit codes a hook may print JSON on stdout, e.g. for PreToolUse
    {"hookSpecificOutput": {"hookEventName": "PreToolUse",
      "permissionDecision": "deny" | "allow" | "ask", "permissionDecisionReason": "..."}}
  - PreToolUse hooks run before permission rules, and still apply in bypassPermissions mode.
  - Hooks run with YOUR user's permissions: review hook code like any script you run.
  - Distractor: "Use a Stop hook to block dangerous commands." Too late: the command has
    run. Blocking happens in PreToolUse.
  - Distractor: "PostToolUse can undo a bad edit." It runs after the tool; it can report
    or fix up, not prevent.

RUN
  python3 guard.py --demo        offline: runs sample events through the guard
  echo '<event json>' | python3 guard.py ; echo $?
"""
from __future__ import annotations

import json
import re
import sys

# ---------------------------------------------------------------------------
# What this guard blocks.
#   Each rule is (tool name, field in tool_input, regex, reason). The reason goes to
#   stderr; with exit code 2 Claude Code feeds that text back to Claude, so write it as
#   an instruction Claude can act on ("use X instead"), not just "denied".
# ---------------------------------------------------------------------------
RULES: list[tuple[str, str, re.Pattern[str], str]] = [
    ("Bash", "command", re.compile(r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME|\.\.?)(\s|/?$)"),
     "Recursive delete of a root, home or parent folder is blocked. Delete specific paths instead."),
    ("Bash", "command", re.compile(r"\bgit\s+push\b.*(--force|-f\b).*\b(main|master)\b|\bgit\s+push\b.*\b(main|master)\b.*(--force|-f\b)"),
     "Force-push to main is blocked. Push a branch and open a pull request."),
    ("Bash", "command", re.compile(r"\b(cat|less|head|tail|grep)\b[^|;&]*\.env\b(?!\.example)"),
     "Reading .env through the shell is blocked. Use .env.example to learn the variable names."),
    ("Edit", "file_path", re.compile(r"(^|/)migrations/applied/"),
     "Applied migrations are history and must not be edited. Write a new migration."),
    ("Write", "file_path", re.compile(r"(^|/)migrations/applied/"),
     "Applied migrations are history and must not be rewritten. Write a new migration."),
]


def decide(event: dict) -> tuple[int, str]:
    """Return (exit code, message) for one hook event.

    0 -> allow the call (nothing printed)
    2 -> block the call; the message goes to stderr and back to Claude
    """
    # Only PreToolUse is handled here; any other event passes through untouched.
    if event.get("hook_event_name") != "PreToolUse":
        return 0, ""
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    for rule_tool, field, pattern, reason in RULES:
        if tool == rule_tool and pattern.search(str(tool_input.get(field, ""))):
            return 2, f"Blocked by guard.py: {reason}"
    return 0, ""


def main() -> int:
    # -----------------------------------------------------------------------
    # The hook contract:
    #   stdin  one JSON object describing the event
    #   exit   0 allow / 2 block with stderr to Claude / other: non-blocking error
    # A hook that crashes on bad input must not block work by accident, so malformed
    # JSON exits 1 (non-blocking: the user sees the error, the call proceeds).
    # -----------------------------------------------------------------------
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        print(f"guard.py: could not parse hook input: {exc}", file=sys.stderr)
        return 1
    code, message = decide(event)
    if message:
        print(message, file=sys.stderr)
    return code


def demo() -> None:
    """Offline: run sample events through decide() and show the exit codes."""
    samples = [
        ("Bash", {"command": "rm -rf /"}),
        ("Bash", {"command": "rm -rf build/"}),
        ("Bash", {"command": "git push --force origin main"}),
        ("Bash", {"command": "git push origin feat/refunds"}),
        ("Bash", {"command": "cat .env"}),
        ("Bash", {"command": "cat .env.example"}),
        ("Edit", {"file_path": "db/migrations/applied/0007_add_refunds.sql"}),
        ("Read", {"file_path": "src/app.py"}),
    ]
    for tool, tool_input in samples:
        code, message = decide({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input})
        verdict = "BLOCK (exit 2)" if code == 2 else "allow (exit 0)"
        print(f"{verdict:15} {tool:5} {json.dumps(tool_input)}")
        if message:
            print(f"{'':15} stderr -> {message}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--demo"]:
        demo()
    else:
        sys.exit(main())
