"""3B.02 · Load Order and Conflict Resolution

Problem: Several CLAUDE.md files, rules and imports can load into one session,
and when two of them contradict each other Claude may follow either one. Without
seeing which files actually loaded, and in what order, you're left guessing where
an instruction came from.

Solution: Nothing overrides anything: every file that loads is concatenated into
context, and Claude reads all of them. The order is managed policy, user
(~/.claude/CLAUDE.md), then each folder from the filesystem root down to where
you started, with CLAUDE.local.md right after CLAUDE.md in the same folder, so
instructions closer to your working folder are read last. Subfolder CLAUDE.md
files and rules with `paths:` load later, when Claude reads a file they cover,
and @imports load with the file that imports them. Fix conflicts by editing the
files, not by hoping the later one wins. Rules that must hold belong in settings
(permissions, hooks), which do have precedence: managed > command line > local >
project > user. This hook records what actually loaded, so you can see the order
instead of guessing: each InstructionsLoaded event is appended to
.claude/instructions-log.jsonl.

Flow:
  Hook:   settings.json registers it -> a file loads -> event appended to the log
  Report: group events by session -> list in load order -> say why each loaded
  Demo:   build a sample project -> one headless session -> print the report

Save it as .claude/hooks/instructions_log.py and register it with
3B.02-1-settings.json.

Run: python 3B.02-2-instructions_log.py --report   (print the log)
     python 3B.02-2-instructions_log.py --demo     (build a sample project, run
     one headless session in it, print what loaded; needs Claude Code)
"""

# Standard library only: a hook should start fast and need no installs.
import json        # events arrive as JSON; the log is JSON Lines
import os          # CLAUDE_PROJECT_DIR, which Claude Code sets for hooks
import shutil      # finds the claude binary for the demo
import subprocess  # runs the demo's headless session
import sys         # stdin for the hook, argv for --report and --demo
import tempfile    # a throwaway folder for the demo project
from pathlib import Path

# Step 1 happens in 3B.02-1-settings.json: it registers this file as the
# InstructionsLoaded hook. The log it writes sits under the project root.
LOG = Path(".claude") / "instructions-log.jsonl"


# Step 3: appends one InstructionsLoaded event to the log.
def record(event: dict) -> None:
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event["cwd"])  # project root
    # The fields worth keeping: which file, which scope, why it loaded, and the
    # file or import that triggered it.
    keep = ("session_id", "file_path", "memory_type", "load_reason", "globs",
            "trigger_file_path", "parent_file_path")
    with open(root / LOG, "a", encoding="utf-8") as log:  # append, never overwrite
        log.write(json.dumps({k: event[k] for k in keep if k in event}) + "\n")


# Shortens a path for the report: relative to the project, or ~/ for home.
def show(path: str | None, root: Path) -> str:
    if not path:
        return ""  # nothing to show
    p = Path(path)
    for base, prefix in ((root, ""), (Path.home(), "~/")):
        if p.is_relative_to(base):  # inside the project, or home?
            return prefix + p.relative_to(base).as_posix()
    return p.as_posix()


# Prints the log as one table per session, in the order the files loaded.
def report(root: Path) -> None:
    # No log means the hook never ran, often because hooks are switched off.
    if not (root / LOG).exists():
        print("No InstructionsLoaded events were recorded. Check /hooks in a "  # hint
              "session: if it says only managed hooks run, your organisation "
              "has set allowManagedHooksOnly and settings-file hooks are off.")
        return
    # Step 4: group the events by session; each keeps the order it was logged in.
    rows = [json.loads(line) for line in (root / LOG).open(encoding="utf-8")]
    sessions: dict[str, list] = {}  # session id -> its events, in load order
    for row in rows:
        sessions.setdefault(row.get("session_id", "?"), []).append(row)
    # Step 5: one table per session, numbered in load order.
    for session, events in sessions.items():
        print(f"Session {session[:8]}: {len(events)} file(s), in load order\n")
        print(f"  {'#':>2}  {'scope':<8}{'reason':<18}{'file':<28}because of")  # header
        for n, e in enumerate(events, 1):
            # Step 6: why it loaded: the file Claude read, the file that imported
            # it, or the globs of a path-scoped rule.
            why = show(e.get("trigger_file_path"), root)
            if e.get("parent_file_path"):
                why = "imported by " + show(e["parent_file_path"], root)  # an @import
            if e.get("globs"):
                why += f"  (paths: {', '.join(e['globs'])})"  # a rule's globs
            print(f"  {n:>2}  {e.get('memory_type', ''):<8}"
                  f"{e.get('load_reason', ''):<18}"
                  f"{show(e['file_path'], root):<28}{why}")
        print()  # a blank line between sessions


# The demo project: one of each kind of instruction file, and a file in api/ to read.
DEMO = {
    # Loaded at launch: the project file (it imports docs/notes.md) and the local file.
    "CLAUDE.md": "# Demo shop\nUse 4-space indents.\nTeam notes: @docs/notes.md\n",
    "CLAUDE.local.md": "My local API runs on port 18080.\n",
    "docs/notes.md": "Releases go out on Tuesdays.\n",  # loads with CLAUDE.md
    # Rules: style.md has no paths, so it loads at launch; api.md waits for api/**.
    ".claude/rules/style.md": "Prefer small functions.\n",
    ".claude/rules/api.md": "---\npaths:\n  - \"api/**\"\n---\nReturn JSON errors.\n",
    # Loaded on demand: api/CLAUDE.md, once Claude reads a file in api/.
    "api/CLAUDE.md": "Handlers in this folder must validate input.\n",
    "api/routes.py": "def health():\n    return {'ok': True}\n",  # the file the demo reads
}


# Builds the demo project, runs one headless session in it, and prints the report.
def demo() -> None:
    claude = shutil.which("claude")  # the CLI's full path, or None
    if not claude:
        sys.exit("Claude Code isn't on PATH. Install it first.")
    # Step 7: write the demo project into a throwaway folder.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()  # the demo project's root
        for name, body in DEMO.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(body)
        # Step 1 for the demo: register this same file as its InstructionsLoaded hook.
        hook = f'python "{Path(__file__).resolve().as_posix()}"'  # run this file
        settings = {"hooks": {"InstructionsLoaded": [
            {"hooks": [{"type": "command", "command": hook, "timeout": 10}]}]}}
        (root / ".claude" / "settings.json").write_text(json.dumps(settings))
        # Step 8: one headless session that reads api/routes.py, so api/CLAUDE.md
        # and the api rule load on demand. Steps 2-3 run once for every loaded file.
        subprocess.run([claude, "-p", "Read api/routes.py and say in one line what "
                        "it does.", "--tools", "Read", "--allowedTools", "Read",  # read-only
                        "--permission-mode", "dontAsk", "--max-turns", "4",  # no prompts
                        "--max-budget-usd", "0.50", "--strict-mcp-config",
                        "--no-session-persistence"],
                       cwd=root, capture_output=True)
        # Step 9: print what loaded, in order.
        report(root)


# Three ways to run: --demo, --report, or as the hook, with an event on stdin.
if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()  # build, run and report
    elif "--report" in sys.argv:
        report(Path.cwd())  # the log of the project you're in
    else:
        # Step 2: as the hook, Claude Code runs this once per loaded file and sends
        # the InstructionsLoaded event as JSON on stdin.
        record(json.load(sys.stdin))
