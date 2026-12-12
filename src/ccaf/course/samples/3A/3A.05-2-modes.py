"""3A.05 · Claude Code Permission Modes

Problem: Claude Code asks before many actions, which is safe at the keyboard but
stalls a scripted run. Headless runs (-p) have nobody to answer a prompt, so
anything that would ask is denied instead, and it isn't obvious which mode or
rule lets a given action through, or which one switches off too much.

Solution: A permission mode sets what Claude may do without asking (the six modes
are listed below). Shift+Tab cycles default → acceptEdits → plan in the CLI; to
start in a mode, pass --permission-mode or set permissions.defaultMode in
settings.json. Rules sit alongside the mode and are checked in a fixed order:
deny, then ask, then allow. A deny rule always wins, even over a narrower allow
rule. 3A.05-1-settings.json is a team baseline: it pre-approves the safe
commands, asks before pushing, denies secrets and network tools, and turns off
bypass mode. This script asks Claude to make the same one-word edit under
different modes, each in a fresh folder, and reports what happened.

Flow:
  Rule order: deny rule? -> ask rule? -> allow rule? -> else the mode decides
  Each run:   fresh notes.txt -> claude -p in one mode -> file changed? -> denials + cost row ↺
  Summary:    total cost -> only acceptEdits or an allow rule edits

The modes:
  default            asks before edits, most shell commands and network use.
                     Shown as "Manual" in the UI; `manual` is an alias.
  acceptEdits        also edits files and runs mkdir/touch/mv/cp in the project
  plan               reads and explores, but doesn't edit source files
  auto               a classifier model reviews each risky action instead of you
  dontAsk            anything that would prompt is denied (for locked-down CI)
  bypassPermissions  skips prompts; only for throwaway containers and VMs

Run: install Claude Code and log in (or set ANTHROPIC_API_KEY), then
  python 3A.05-2-modes.py
"""

# Standard library only: the script drives the claude CLI rather than an SDK.
import json        # parses the JSON result of each run
import shutil      # finds the claude binary on PATH
import subprocess  # runs claude once per mode
import sys         # exits with a message if claude is missing
import tempfile    # a fresh folder for every run
from pathlib import Path

# The task: one small edit, so the only question is whether it's allowed.
TASK = "In notes.txt, change the word draft to final. Do nothing else."
# Flags that keep the five runs small and cheap.
LEAN = [
    "--tools", "Read,Edit",                      # only the tools the task needs
    "--strict-mcp-config",                       # no MCP servers
    "--exclude-dynamic-system-prompt-sections",  # same prompt in every folder,
    "--no-session-persistence",                  # so runs 2-5 hit the cache
]
# Steps 1-4 happen inside Claude Code on every tool call: a deny rule wins, then
# ask, then allow, and with no matching rule the mode decides. 3A.05-1-settings.json
# shows all three lists; here, one run adds an allow rule (step 3).
RUNS = [  # (permission mode, extra --allowedTools rule)
    ("plan", None),         # reads and explores, but doesn't edit
    ("default", None),      # would ask, but nobody is there to answer
    ("dontAsk", None),      # anything that would prompt is denied
    ("default", "Edit"),    # same mode, but an allow rule pre-approves the edit
    ("acceptEdits", None),  # edits files without asking
]


# One run: a fresh folder, one mode, then check the file and what was denied.
def attempt(claude: str, mode: str, allow: str | None) -> dict:
    # Step 5: a fresh folder holding notes.txt, deleted after the run.
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp).resolve()  # long path, so reads count as in-project
        notes = workdir / "notes.txt"
        notes.write_text("status: draft\n")
        # Step 6: run the task headless (-p) in this mode, with caps on turns and spend.
        command = [claude, "-p", TASK, "--permission-mode", mode,  # one prompt, one mode
                   "--output-format", "json", "--max-turns", "4",
                   "--max-budget-usd", "0.50", *LEAN]
        if allow:
            command += ["--allowedTools", allow]  # step 3: an allow rule for this run
        out = subprocess.run(command, cwd=workdir, capture_output=True,
                             text=True, encoding="utf-8").stdout
        result = json.loads(out) if out.strip().startswith("{") else {}  # {} if no JSON
        # Report what happened: the file itself, the denials and the cost.
        return {
            "changed": "final" in notes.read_text(),  # Step 7: did the edit land?
            "denied": sorted({d.get("tool_name", "?")  # tools that were refused
                              for d in result.get("permission_denials") or []}),
            "turns": result.get("num_turns"),  # how many turns the run took
            "cost": result.get("total_cost_usd") or 0.0,
        }


# Runs every (mode, rule) pair, prints one row per run, then the total cost.
def main() -> None:
    claude = shutil.which("claude")  # the CLI's full path, or None
    if not claude:
        sys.exit("Claude Code isn't on PATH. Install it first.")
    # The table header; one row per run follows.
    print(f"{'mode':<12}{'allow rule':<12}{'file changed':<14}{'denied':<22}cost")
    total = 0.0
    # Steps 5-8 for each run, then on to the next one.
    for mode, allow in RUNS:
        r = attempt(claude, mode, allow)
        total += r["cost"]
        # Step 8: one row: did the file change, what was denied, what it cost.
        print(f"{mode:<12}{allow or '-':<12}{'yes' if r['changed'] else 'no':<14}"
              f"{', '.join(r['denied']) or '-':<22}${r['cost']:.4f}")
    # Steps 9-10: the total cost, and which runs could edit without a person.
    print(f"\nTotal ${total:.4f}. Only acceptEdits, or an allow rule, lets the edit "
          "through without a person to approve it.")


# Run the whole comparison when the file is run directly.
if __name__ == "__main__":
    main()
