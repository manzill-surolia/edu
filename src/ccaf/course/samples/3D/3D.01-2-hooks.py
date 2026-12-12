"""3D.01 · Real-World Hook Applications — Logging, Linting, Safety Nets

Problem: Some jobs must happen on every edit, every tool call or every stop,
and a line in CLAUDE.md only asks Claude to remember them. Files get left
unformatted, a recursive delete of a broad path or a force-push to main slips
through, nobody can see afterwards what ran, you miss the moment Claude is
waiting for you, Claude stops while tests fail, and nobody knows what the
session cost.

Solution: Six hook patterns in one script, picked by the first argument and
registered on their events in 3D.01-1-settings.json. Every handler reads the
event JSON from stdin. Exit 0 with no output means "carry on"; JSON output
can deny a tool call, block a stop with a reason Claude reads, or show a
message. "if" narrows the guard so it only starts for rm, Remove-Item and git
push, the audit runs async so it never slows Claude down, and
stop_hook_active keeps the test hook from looping. Hooks run in your shell
with your permissions, so review hook code like any other code you run.

Flow:
  Dispatch:      event JSON on stdin -> argument picks a handler -> exit 0 or JSON reply
  Around a tool: guard denies risky commands -> formatter tidies the edit -> audit line, async
  Waiting/done:  desktop notification -> changed files? run tests -> failure blocks the stop -> estimate the cost

Save as .claude/hooks/hooks.py and register it with 3D.01-1-settings.json:

  format  PostToolUse on Edit|Write: run the formatter for that file type, so
          formatting never needs a line in CLAUDE.md
  guard   PreToolUse on Bash|PowerShell, narrowed with "if" so it only starts
          for rm, Remove-Item and git push: deny recursive deletes of broad
          paths and force-pushes to main
  audit   PostToolUse on every tool, async: append one JSON line per call to
          .claude/audit.jsonl without slowing Claude down
  notify  Notification (permission_prompt, idle_prompt) and Stop: a desktop
          notification through the terminal (OSC 9), plus a status line
  tests   Stop: if files changed, run the tests; on failure block the stop and
          hand Claude the output. stop_hook_active prevents an endless loop
  cost    Stop and SessionEnd: hooks get no cost data, so add up the token
          usage in the session transcript and price it. It's an estimate;
          /cost and the usage page are the real numbers

Run: echo '{"hook_event_name": "PreToolUse", "tool_name": "Bash",
  "tool_input": {"command": "rm -rf ~"}}' | python hooks.py guard
"""

# Standard library only: hooks should start fast and need nothing installed.
import json        # events in, decisions out
import os          # CLAUDE_PROJECT_DIR and TEST_CMD
import re          # the dangerous-command patterns
import shutil      # is a formatter installed?
import subprocess  # formatters, git and the test command
import sys         # argv picks the handler; stdin carries the event
import time        # timestamps for the audit and cost logs
from pathlib import Path

# Prices for the cost estimate, matched by model-name prefix.
PRICES = {  # USD per million tokens: input, output, cache write (5 min), cache read
    "claude-fable-5-1": (10.00, 50.00, 12.50, 0.25),
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.20),  # also used for unknown models
    "claude-sonnet-4-6": (3.00, 15.00, 3.75, 0.30),
    "claude-haiku-4-5": (1.00, 5.00, 1.25, 0.10),
}
# File extension -> formatter commands, tried in order; the first installed one runs.
FORMATTERS = {
    ".py": [["ruff", "format"], ["black", "-q"]],  # ruff if installed, else black
    ".js": [["prettier", "--write"]], ".ts": [["prettier", "--write"]],
    ".tsx": [["prettier", "--write"]], ".json": [["prettier", "--write"]],
    ".css": [["prettier", "--write"]], ".md": [["prettier", "--write"]],
    ".go": [["gofmt", "-w"]], ".rs": [["rustfmt"]],  # each language's own tool
}
# Commands the guard denies: (pattern, the reason Claude is shown). Each reason
# says what to do instead, so Claude can pick a safer command.
DANGER = [
    # rm with -r or -R aimed at /, ~, ., .., * or $HOME
    (re.compile(r"\brm\s+(-\w*[rR]\w*\s+)+(/|~|\.\.?|\*|\$HOME)(\s|/?$)"),
     "Recursive delete of a broad path. Delete specific files instead."),
    # PowerShell's Remove-Item -Recurse aimed at a root, ~, ., .., * or C:\
    (re.compile(r"Remove-Item\b.*-Recurse.*\s(\\|/|~|\.\.?|\*|C:\\?)(\s|$)", re.I),
     "Recursive delete of a broad path. Delete specific files instead."),
    # git push with --force or -f, to main or master
    (re.compile(r"git\s+push\b.*(--force\b|-f\b).*\b(main|master)\b"),
     "Force-push to main is blocked. Push a branch and open a PR."),
]


# The project root: CLAUDE_PROJECT_DIR when Claude Code sets it, else the event's cwd.
def project(event: dict) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")


# Step 3: print a JSON reply for Claude Code and exit 0. The JSON, not the exit
# code, carries the decision.
def emit(payload: dict) -> int:
    print(json.dumps(payload))
    return 0


# Step 5 (PostToolUse on Edit|Write): run the first installed formatter for the
# edited file's type, so formatting never needs a line in CLAUDE.md.
def format_file(event: dict) -> int:
    path = Path(event.get("tool_input", {}).get("file_path", ""))  # the file just edited
    for command in FORMATTERS.get(path.suffix.lower(), []):
        if shutil.which(command[0]):  # skip formatters that aren't installed
            subprocess.run([*command, str(path)], capture_output=True, timeout=60)
            break
    return 0  # a missing formatter is not Claude's problem


# Step 4 (PreToolUse on Bash|PowerShell, started only for rm, Remove-Item and
# git push): deny the call if the command matches a DANGER pattern.
def guard(event: dict) -> int:
    command = event.get("tool_input", {}).get("command", "")  # the command to check
    for pattern, reason in DANGER:
        if pattern.search(command):
            # A deny stops the tool call, and Claude sees the reason.
            return emit({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",  # stop this tool call
                "permissionDecisionReason": reason,  # what Claude reads
            }})
    return 0  # nothing matched: the command runs as normal


# Step 6 (PostToolUse on every tool, async): append one JSON line per call to
# .claude/audit.jsonl. Async means Claude doesn't wait for it.
def audit(event: dict) -> int:
    args = event.get("tool_input", {})
    row = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"),  # one row per tool call
           "session": event.get("session_id"), "tool": event.get("tool_name"),
           "target": args.get("command") or args.get("file_path")  # what it acted on
           or args.get("pattern") or args.get("url")}
    log = project(event) / ".claude" / "audit.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)  # first call: create .claude/
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return 0


# Step 7 (Notification and Stop): a desktop notification through the terminal
# (OSC 9) plus a status line, so you know Claude is waiting or done.
def notify(event: dict) -> int:
    if event.get("hook_event_name") == "Stop":  # done: quote its last reply
        text = "Claude finished: " + (event.get("last_assistant_message") or "")[:80]
    else:  # a permission or idle prompt: Claude Code's own message
        text = event.get("message") or "Claude Code needs your attention"
    text = text.replace("\n", " ").replace("\x07", "")  # one line; BEL would end OSC 9
    return emit({"systemMessage": text, "terminalSequence": f"\x1b]9;{text}\x07"})


# Steps 8-9 (Stop): if files changed, run the tests; on failure block the stop
# and hand Claude the output, so it keeps working until they pass.
def run_tests(event: dict) -> int:
    root = project(event)
    if event.get("stop_hook_active"):
        return 0  # Claude is already continuing because of this hook
    # Step 8: a clean working tree means there's nothing new to test.
    changed = subprocess.run(["git", "status", "--porcelain"], cwd=root,
                             capture_output=True, text=True).stdout.strip()
    if not changed:
        return 0  # nothing changed: let Claude stop
    # TEST_CMD wins; otherwise npm test for a Node project, pytest for the rest.
    command = os.environ.get("TEST_CMD") or (
        "npm test" if (root / "package.json").exists() else "python -m pytest -q")
    result = subprocess.run(command, cwd=root, shell=True, capture_output=True,
                            text=True, timeout=240)  # inside the hook's 300 s timeout
    if result.returncode == 0:
        return 0  # tests pass: let Claude stop
    # Step 9: block the stop. The reason, with the last 30 lines of output, is
    # what Claude sees, so it knows what to fix.
    tail = "\n".join((result.stdout + result.stderr).splitlines()[-30:])
    return emit({"decision": "block",
                 "reason": f"`{command}` failed. Fix it, then finish:\n{tail}"})


# Step 10 (Stop and SessionEnd): hooks get no cost data, so price the token
# usage in the session transcript. An estimate: /cost has the real numbers.
def cost(event: dict) -> int:
    # The transcript writes one entry per content block, each repeating the
    # message's usage, so key by message id to count every request once.
    usage: dict[str, tuple] = {}
    path = Path(event.get("transcript_path") or "")  # JSON lines, one entry each
    for line in path.open(encoding="utf-8") if path.is_file() else []:
        entry = json.loads(line)
        msg = entry.get("message") or {}
        if entry.get("type") == "assistant" and msg.get("usage"):  # Claude's replies
            usage[msg.get("id")] = (msg.get("model", ""), msg["usage"])
    # Price each request at its model's rates; unknown models get Sonnet 5.5's.
    total, tokens = 0.0, 0
    for model, u in usage.values():
        price = next((p for m, p in PRICES.items() if model.startswith(m)),  # by prefix
                     PRICES["claude-sonnet-5-5"])
        parts = (u.get("input_tokens", 0), u.get("output_tokens", 0),  # PRICES' order
                 u.get("cache_creation_input_tokens", 0),
                 u.get("cache_read_input_tokens", 0))
        tokens += sum(parts)
        total += sum(n * p for n, p in zip(parts, price)) / 1_000_000  # per million
    summary = f"~{tokens:,} tokens, about ${total:.2f} ({len(usage)} requests)"
    # SessionEnd: append a row to .claude/costs.csv. Stop: show it in the session.
    if event.get("hook_event_name") == "SessionEnd":
        with (project(event) / ".claude" / "costs.csv").open("a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M')},{event.get('session_id')},"
                    f"{tokens},{total:.4f}\n")  # date, session, tokens, USD
        return 0
    return emit({"systemMessage": f"Session so far: {summary}"})


# Step 2: the first argument names the handler, as in 3D.01-1-settings.json.
HANDLERS = {"format": format_file, "guard": guard, "audit": audit,
            "notify": notify, "tests": run_tests, "cost": cost}

# Every hook call lands here: pick the handler, pass it the event, and exit
# with its code (0 means carry on).
if __name__ == "__main__":
    handler = HANDLERS.get(sys.argv[1] if len(sys.argv) > 1 else "")  # Step 2
    if not handler:
        sys.exit(f"usage: hooks.py {{{'|'.join(HANDLERS)}}} < event.json")
    sys.exit(handler(json.load(sys.stdin)))  # Steps 1 and 3: event in, exit code out
