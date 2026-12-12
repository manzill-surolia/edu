"""3C.08 · Plan Mode — When and Why to Plan First

Problem: When a change touches several files, when you don't know the code
yet, or when a wrong first step is expensive, letting Claude start editing
straight away means a bad approach shows up only after files have changed.
(For a one-line fix, planning first isn't worth it.)

Solution: Plan first. Plan mode is a read-only phase: Claude reads code and
runs read-only commands, then proposes a plan, and it can't edit source files
until someone approves. This script runs the planning phase headless and asks
for the plan as JSON (--json-schema): ordered steps, the files each one
touches, risks and open questions. A person, or a CI check, reviews it at the
gate. With --approve, the same session resumes in acceptEdits mode and
carries the plan out.

Flow:
  Plan: write a tiny project -> claude -p in plan mode -> plan comes back as JSON -> show it, files untouched
  Gate: --approve given -> resume in acceptEdits -> implement and run tests -> list changed files

Getting into plan mode:
  - Shift+Tab until the status bar says plan mode, or /plan <prompt>
  - claude --permission-mode plan
  - permissions.defaultMode "plan" in settings (3C.08-1-settings.json), for
    repos where every session should start by planning. plansDirectory keeps
    the plan files in the repo, where they can be reviewed
  - the opusplan model alias plans with Opus and builds with Sonnet
In the CLI the approval gate offers: approve and continue (in auto or
accept-edits mode), approve and review each edit, or keep planning with your
feedback. Ctrl+G opens the plan in your editor first.

Run: install Claude Code and log in (or set ANTHROPIC_API_KEY), then
  python 3C.08-2-plan.py [--approve]
"""

# Standard library only: json for the schema and the CLI's output, shutil to
# find the claude CLI, subprocess to run it, tempfile for a throwaway project.
import json
import shutil
import subprocess
import sys  # the --approve flag, and exiting with a message
import tempfile
from pathlib import Path

# The task: a change worth planning first. The prompt says not to implement it.
TASK = ("Add discount codes to the cart: a code gives a percentage off the "
        "total, codes come from a fixed list, unknown codes are rejected. Plan "
        "the change; don't implement it.")
# The plan's shape, passed to --json-schema. The reply must match it, so a
# person or a script can review every plan the same way.
SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},  # the change in a sentence or two
        "steps": {"type": "array", "items": {  # ordered steps, each with its files
            "type": "object",
            "properties": {"action": {"type": "string"},  # what to do
                           "files": {"type": "array", "items": {"type": "string"}}},  # where
            "required": ["action", "files"]}},
        "risks": {"type": "array", "items": {  # what could go wrong, and how to avoid it
            "type": "object",
            "properties": {"risk": {"type": "string"},  # the risk
                           "mitigation": {"type": "string"}},  # and its mitigation
            "required": ["risk", "mitigation"]}},
        "open_questions": {"type": "array", "items": {"type": "string"}},  # gaps, not guesses
    },
    "required": ["summary", "steps", "risks", "open_questions"],  # all four, every time
}
# Step 1: a tiny project to plan against: a Cart class and one test.
PROJECT = {
    "shop/cart.py": "class Cart:\n    def __init__(self):\n        self.items = []\n\n"
                    "    def add(self, name, price, qty=1):\n"  # stores (name, price, qty)
                    "        self.items.append((name, price, qty))\n\n"
                    "    def total(self):\n"  # where a discount would apply
                    "        return sum(p * q for _, p, q in self.items)\n",
    "tests/test_cart.py": "from shop.cart import Cart\n\n\ndef test_total():\n"  # one test
                          "    c = Cart()\n    c.add('pen', 2.5, 2)\n"
                          "    assert c.total() == 5.0\n",
}
# Flags that keep every run lean: no MCP servers, and no dynamic sections in
# the system prompt.
LEAN = ["--strict-mcp-config", "--exclude-dynamic-system-prompt-sections"]


# Runs the claude CLI headless with the lean flags, JSON output and a $1 budget
# cap, and returns its JSON result ({} if it printed none).
def claude(args: list[str], cwd: Path) -> dict:
    out = subprocess.run([shutil.which("claude") or "claude", *args, *LEAN,  # CLI + flags
                          "--output-format", "json", "--max-budget-usd", "1.00"],
                         cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    return json.loads(out.stdout) if out.stdout.strip().startswith("{") else {}


# Prints the plan for the reviewer: summary, numbered steps with their files,
# risks with mitigations, and open questions.
def show(plan: dict) -> None:
    print(f"PLAN: {plan['summary']}\n")
    for n, step in enumerate(plan["steps"], 1):  # steps in order, numbered from 1
        print(f"  {n}. {step['action']}")
        print(f"     files: {', '.join(step['files']) or '-'}")
    print("\nRISKS:")  # then each risk with its mitigation
    for r in plan["risks"]:
        print(f"  - {r['risk']}  →  {r['mitigation']}")
    print("\nOPEN QUESTIONS:", *(plan["open_questions"] or ["none"]), sep="\n  - ")


# Plans in a throwaway copy of PROJECT, shows the plan, and builds it only when
# --approve is passed.
def main(approve: bool) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        # Step 1: write the tiny project into the temp folder.
        for name, body in PROJECT.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(body)
        # Step 2: the planning run. Plan mode keeps Claude read-only, and the
        # tool list holds only read tools.
        result = claude(["-p", TASK, "--permission-mode", "plan",
                         "--tools", "Read,Glob,Grep", "--max-turns", "10",
                         "--json-schema", json.dumps(SCHEMA)], root)  # Step 3: plan as JSON
        plan = result.get("structured_output")  # the schema-checked plan
        if not plan:  # the run failed, or ran out of turns or budget
            sys.exit(f"No plan returned: {result.get('subtype')} "
                     f"{result.get('result', '')[:200]}")
        # Step 4: show the plan, and check that planning left every file as it was.
        show(plan)  # for the person or CI check at the gate
        untouched = all((root / n).read_text() == body for n, body in PROJECT.items())
        print(f"\nPlanning cost ${result.get('total_cost_usd', 0):.4f}. Source "
              f"files {'untouched' if untouched else 'CHANGED'} while planning.")
        # Step 5: the gate. Without --approve the plan stays a proposal.
        if not approve:
            print("Not approved. Rerun with --approve to carry the plan out.")
            return
        # Steps 6-7: resume the same session, so Claude keeps the plan and what
        # it read, now in acceptEdits mode, and have it implement and test.
        done = claude(["-p", "The plan is approved. Implement it, then run the "
                       "tests with python -m pytest -q.", "--resume",
                       result["session_id"], "--permission-mode", "acceptEdits",
                       "--tools", "Read,Edit,Write,Glob,Grep,Bash",  # edit tools now
                       "--allowedTools", "Bash(python -m pytest *)",
                       "--max-turns", "20"], root)
        print(f"\nImplementation: {done.get('subtype')}, "
              f"${done.get('total_cost_usd', 0):.4f} in total")  # includes planning
        # Step 8: list every .py file that differs from PROJECT or is new.
        changed = [p.relative_to(root).as_posix() for p in sorted(root.rglob("*.py"))
                   if PROJECT.get(p.relative_to(root).as_posix()) != p.read_text()]
        print("Files changed or added:", ", ".join(changed) or "none")


# Pass --approve to let the build run after the plan is shown.
if __name__ == "__main__":
    main("--approve" in sys.argv)
