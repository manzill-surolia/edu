"""3C.07 · Hook Lifecycle Events

Problem: Hooks fire at fixed points in a session, and what a hook can do
depends on its event. Exit code 2 is the block: on PreToolUse it stops the
tool call, on UserPromptSubmit it drops the prompt, on Stop it keeps Claude
working. On events that report something that already happened (PostToolUse,
Notification, SessionEnd) it can't undo anything, and PermissionRequest
decides through JSON, not exit 2. Without seeing which events fire, when and
in what order, it's easy to hang a guard on an event that can only observe.

Solution: Register one tracer on every event and watch a real session. Save
it as .claude/hooks/trace.py and register it with 3C.07-1-settings.json. It
only observes: it records every event in .claude/trace.jsonl and prints
nothing, so it never changes what Claude does. The report prints a timeline
with each event's cadence and what exit 2 would have done at that point. To
keep a slow observer off the critical path, add "async": true to its entry;
this one is quick, and running it inline keeps the recorded order exact.
1D.08 shows hooks that do block.

Flow:
  Record: event fires -> read the event JSON -> one-line detail -> append to trace.jsonl
  Report: read trace.jsonl -> add each event's cadence -> what exit 2 would do
  Demo:   temp project, every event hooked -> one headless claude -p run -> print the report

Hooks fire at three cadences:
  session  SessionStart, InstructionsLoaded, PreCompact, PostCompact,
           SessionEnd: once, or when context is loaded or compacted
  turn     UserPromptSubmit, Notification, Stop, StopFailure: once per prompt
  tool     PreToolUse, PermissionRequest, PostToolUse, PostToolUseFailure,
           PostToolBatch: around every tool call
  (SubagentStart and SubagentStop bracket each subagent.)
Any exit code other than 0 or 2 is a hook error: logged, and the session
carries on.

Run: python 3C.07-2-trace.py --report   (timeline of .claude/trace.jsonl)
     python 3C.07-2-trace.py --demo     (sample project + one headless run;
     needs Claude Code)
"""

# Standard library only, so the hook starts fast and needs nothing installed.
import json        # events arrive as JSON, and the log is JSON lines
import os          # CLAUDE_PROJECT_DIR
import shutil      # finds the claude CLI for the demo
import subprocess  # runs the demo's headless session
import sys         # arguments and stdin
import tempfile    # the demo's throwaway project
import time        # timestamps
from pathlib import Path

# Where events are recorded, relative to the project root: one JSON row each.
LOG = Path(".claude") / "trace.jsonl"
# Each event's cadence: how often it fires.
CADENCE = {
    # session: once, or when context is loaded or compacted
    "SessionStart": "session", "InstructionsLoaded": "session",
    "PreCompact": "session", "PostCompact": "session", "SessionEnd": "session",
    # turn: once per prompt. tool: around every tool call
    "UserPromptSubmit": "turn", "Notification": "turn", "Stop": "turn",
    "StopFailure": "turn", "PreToolUse": "tool", "PermissionRequest": "tool",
    "PostToolUse": "tool", "PostToolUseFailure": "tool", "PostToolBatch": "tool",
    # subagent: these two bracket each subagent
    "SubagentStart": "subagent", "SubagentStop": "subagent",
}
# Events missing here only observe: exit 2 can't undo what already happened.
EXIT_2 = {  # what exit code 2 would have done at this point (hooks reference)
    "PreToolUse": "blocks the tool call",
    "UserPromptSubmit": "drops the prompt",
    "Stop": "keeps Claude working",
    "SubagentStop": "keeps the subagent working",  # a subagent's own Stop
    "PostToolBatch": "stops before the next model call",
    "PreCompact": "blocks compaction",
    "PermissionRequest": "ignored; deny with JSON instead",  # decides through JSON
}


# Step 3: a short, one-line description of the event for the timeline: the
# tool, the instructions file, the start of the prompt, or what else it reports.
def detail(e: dict) -> str:
    name = e.get("hook_event_name")
    if "tool_name" in e:  # tool events: which tool
        return e["tool_name"]
    if name == "InstructionsLoaded":  # why it loaded, and which file
        return f"{e.get('load_reason')} {Path(e.get('file_path', '')).name}"
    if name == "UserPromptSubmit":
        return " ".join((e.get("prompt") or "").split())[:40]  # one line
    # Other events: the first field that says something about them.
    return str(e.get("source") or e.get("agent_type") or e.get("notification_type")
               or e.get("trigger") or e.get("reason") or "")


# Step 4: append one row to the log in the project root. Prints nothing, so
# Claude Code reads exit 0 with no output: carry on as normal.
def record(event: dict) -> None:
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd", "."))
    # Time, session, event name and the one-line detail.
    row = {"t": time.time(), "session": event.get("session_id", "?"),
           "event": event.get("hook_event_name"), "detail": detail(event)}
    # Append mode: every hook call adds to the same timeline.
    with open(root / LOG, "a", encoding="utf-8") as log:
        log.write(json.dumps(row) + "\n")


# Step 5: print the recorded events as a timeline, one row per event.
def report(root: Path) -> None:
    # No log yet: most likely the hooks never ran.
    if not (root / LOG).exists():
        print("No events recorded. Check /hooks in a session: if only managed "
              "hooks run, your organisation has set allowManagedHooksOnly.")
        return  # nothing to report
    rows = [json.loads(line) for line in (root / LOG).open(encoding="utf-8")]
    start = rows[0]["t"]  # times are shown relative to the first event
    print(f"{'time':>6}  {'cadence':<9}{'event':<20}{'detail':<26}exit 2 here")  # header
    # Each row: seconds since start, cadence, event, detail, exit 2's effect.
    for r in rows:
        print(f"{r['t'] - start:>5.1f}s  {CADENCE.get(r['event'], '?'):<9}"  # Step 6: cadence
              f"{r['event']:<20}{r['detail'][:25]:<26}"
              f"{EXIT_2.get(r['event'], 'observe only')}")  # Step 7: what exit 2 does here


# Steps 8-10: a throwaway project with this script hooked on every event, one
# short headless session, then the timeline it produced.
def demo() -> None:
    claude = shutil.which("claude")  # the Claude Code CLI
    if not claude:
        sys.exit("Claude Code isn't on PATH. Install it first.")
    # Step 8: the same hook entry, pointing at this file, for every event.
    hook = {"type": "command", "timeout": 5,
            "command": f'python "{Path(__file__).resolve().as_posix()}"'}
    settings = {"hooks": {name: [{"hooks": [hook]}] for name in CADENCE}}  # all events
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()  # deleted when the demo ends
        (root / ".claude").mkdir()
        (root / ".claude" / "settings.json").write_text(json.dumps(settings))
        (root / "CLAUDE.md").write_text("Answer in one line.\n")  # instructions to load
        (root / "README.md").write_text("# Demo\nA tiny project.\n")
        # Step 9: one headless run with read-only tools, dontAsk, tight limits,
        # no MCP servers and no saved session.
        subprocess.run([claude, "-p", "List the files here, then read README.md "
                        "and summarise it.", "--tools", "Read,Glob",  # read-only tools
                        "--allowedTools", "Read,Glob", "--permission-mode",
                        "dontAsk", "--max-turns", "5", "--max-budget-usd", "0.50",  # limits
                        "--strict-mcp-config", "--no-session-persistence"],
                       cwd=root, capture_output=True)  # the log is what matters
        report(root)  # Step 10: the timeline this run recorded


# --demo and --report are for you. With no argument the script is the hook
# itself, run by Claude Code with the event JSON on stdin.
if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--report" in sys.argv:  # Step 5: the current project's timeline
        report(Path.cwd())
    else:
        record(json.load(sys.stdin))  # Steps 1-2: an event fired; read its JSON
