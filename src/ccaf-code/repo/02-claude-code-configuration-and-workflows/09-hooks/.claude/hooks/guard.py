"""
A PreToolUse hook that blocks dangerous Bash, Edit and Write calls.

  - Claude Code sends the event as JSON on stdin.
  - Exit 2 blocks the call, and stderr goes back to Claude as the reason.
  - Exit 0 lets the call through.

Run:
  python3 guard.py --demo                     offline: sample events
                                              through the guard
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
