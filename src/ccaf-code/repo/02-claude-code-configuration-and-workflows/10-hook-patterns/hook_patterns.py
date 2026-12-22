"""
Topic 2.10 · Useful hook patterns — logging, safety nets, and automation
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Matching a need to the right event: audit logging -> PostToolUse; auto-format ->
    PostToolUse on Edit|Write; context injection -> SessionStart / UserPromptSubmit
    (stdout is added to Claude's context); "don't stop while tests fail" -> Stop with
    exit 2; blocking risky calls -> PreToolUse (topic 2.9).
  - Why a hook instead of a CLAUDE.md line: hooks run every time, deterministically.
  - Loop safety: a Stop hook that blocks must check stop_hook_active, or Claude can be
    sent back to work forever.
  - Performance: slow, non-blocking work (logging) runs with "async": true.

KEY IDEAS
  - "Always format after editing" in CLAUDE.md is a request; a PostToolUse formatter is
    a guarantee, and it saves the tokens Claude would spend formatting by hand.
  - For SessionStart and UserPromptSubmit, plain stdout with exit 0 becomes extra
    context. Keep it short: it costs tokens every time.
  - Exit 2 from Stop: Claude is told why (stderr) and keeps working instead of stopping.
  - Distractor: "Use a PreToolUse hook to log what each tool returned." PreToolUse runs
    before the tool; results exist only in PostToolUse.
  - Distractor: "Make the security guard async so it is faster." An async hook cannot
    block anything; guards must be synchronous.

RUN
  python3 hook_patterns.py --demo                offline walkthrough of every handler
  echo '<event json>' | python3 hook_patterns.py <handler>
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(os.environ.get("CLAUDE_PROJECT_DIR", "."))


# ---------------------------------------------------------------------------
# Pattern 1 · LOGGING (PostToolUse, async)
#   One JSON line per tool call gives an audit trail: what ran, on which file, when.
#   Registered with "async": true, so Claude Code does not wait for the disk write.
#   Log the shape of the input, not secrets: commands and paths, never file contents.
# ---------------------------------------------------------------------------
def audit(event: dict, log_path: Path | None = None) -> int:
    tool_input = event.get("tool_input") or {}
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "session": event.get("session_id", ""),
        "tool": event.get("tool_name", ""),
        "target": tool_input.get("command") or tool_input.get("file_path") or tool_input.get("pattern", ""),
    }
    path = log_path or PROJECT / ".claude" / "audit.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return 0


# ---------------------------------------------------------------------------
# Pattern 2 · AUTOMATION: format on edit (PostToolUse, matcher "Edit|Write")
#   Pick the formatter from the file extension. If the formatter is not installed, do
#   nothing: a missing tool must not break the session. Exit 0 either way.
# ---------------------------------------------------------------------------
FORMATTERS = {
    ".py": ["ruff", "format"],
    ".ts": ["npx", "prettier", "--write"],
    ".tsx": ["npx", "prettier", "--write"],
    ".go": ["gofmt", "-w"],
}


def format_file(event: dict, dry_run: bool = False) -> int:
    file_path = (event.get("tool_input") or {}).get("file_path", "")
    cmd = FORMATTERS.get(Path(file_path).suffix)
    if not cmd:
        return 0
    if dry_run:
        print(f"would run: {' '.join(cmd + [file_path])}")
        return 0
    if shutil.which(cmd[0]):
        subprocess.run(cmd + [file_path], capture_output=True)
    return 0


# ---------------------------------------------------------------------------
# Pattern 3 · AUTOMATION: inject context (SessionStart)
#   Whatever a SessionStart hook prints to stdout (exit 0) is added to Claude's context.
#   Use it for facts that change between sessions (current branch, open TODOs), which
#   would go stale in CLAUDE.md.
# ---------------------------------------------------------------------------
def context(event: dict) -> int:
    branch = "unknown"
    if shutil.which("git"):
        out = subprocess.run(["git", "branch", "--show-current"], capture_output=True, text=True)
        branch = out.stdout.strip() or branch
    todo_file = PROJECT / "TODO.md"
    todos = todo_file.read_text(encoding="utf-8").splitlines()[:5] if todo_file.exists() else []
    print(f"Current git branch: {branch}")
    if todos:
        print("Open TODOs:\n" + "\n".join(todos))
    return 0


# ---------------------------------------------------------------------------
# Pattern 4 · SAFETY NET: check the prompt (UserPromptSubmit)
#   Runs before Claude sees the prompt. Exit 2 blocks the prompt and erases it from the
#   conversation; stderr explains why to the USER. Here: stop pasted secrets.
# ---------------------------------------------------------------------------
SECRET = re.compile(r"(AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|password\s*=\s*\S+)", re.I)


def prompt_check(event: dict) -> int:
    if SECRET.search(event.get("prompt", "")):
        print("Prompt blocked: it looks like it contains a secret. Remove it and try again.", file=sys.stderr)
        return 2
    return 0


# ---------------------------------------------------------------------------
# Pattern 5 · SAFETY NET: no stop while tests fail (Stop)
#   Exit 2 from a Stop hook means "don't stop yet": stderr goes to Claude, which keeps
#   working. stop_hook_active is True when Claude is already continuing because of a
#   Stop hook; returning 0 then prevents an endless loop.
# ---------------------------------------------------------------------------
def tests(event: dict, run=None) -> int:
    if event.get("stop_hook_active"):
        return 0
    command = os.environ.get("TEST_CMD", "pytest -q")
    run = run or (lambda: subprocess.run(command, shell=True, capture_output=True, text=True))
    result = run()
    if result.returncode != 0:
        tail = (result.stdout + result.stderr)[-1500:]
        print(f"Tests are failing; fix them before finishing.\n{tail}", file=sys.stderr)
        return 2
    return 0


HANDLERS = {"audit": audit, "format": format_file, "context": context, "prompt-check": prompt_check, "tests": tests}


def demo() -> None:
    """Offline walkthrough: every handler on a sample event, no Claude Code needed."""
    import tempfile
    from types import SimpleNamespace

    log = Path(tempfile.mkdtemp()) / "audit.jsonl"
    audit({"session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "pytest -q"}}, log)
    print("audit        ->", log.read_text().strip())
    print("format       -> ", end="")
    format_file({"tool_input": {"file_path": "src/app.py"}}, dry_run=True)
    print("prompt-check -> exit", prompt_check({"prompt": "deploy with password=hunter2"}))
    print("prompt-check -> exit", prompt_check({"prompt": "add a refunds endpoint"}))
    failing = lambda: SimpleNamespace(returncode=1, stdout="FAILED tests/test_refunds.py::test_partial\n", stderr="")
    print("tests        -> exit", tests({"stop_hook_active": False}, run=failing))
    print("tests        -> exit", tests({"stop_hook_active": True}, run=failing), "(already continuing: no loop)")


def main(argv: list[str]) -> int:
    if argv[:1] == ["--demo"]:
        demo()
        return 0
    if not argv or argv[0] not in HANDLERS:
        print(f"usage: hook_patterns.py {{{'|'.join(HANDLERS)}}} | --demo", file=sys.stderr)
        return 1
    return HANDLERS[argv[0]](json.load(sys.stdin))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
