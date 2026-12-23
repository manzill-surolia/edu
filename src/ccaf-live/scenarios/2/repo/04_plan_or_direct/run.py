"""
S2.4 · Plan mode or direct execution: decide before the first edit
Scenario 2 · Code Generation with Claude Code

WHAT THE EXAM TESTS
  - Plan mode: large changes, several valid approaches, architecture decisions, changes across many files. Claude reads
    and proposes; you approve before it edits.
  - Direct execution: a small change with a clear scope, such as one check in one function.
  - Explore subagent: a search that produces a lot of output, so that only the summary reaches your conversation.

EXAM TRAP
  "Start directly and switch to plan mode if it gets complicated." When the ticket already says it is complicated,
  that means rework. The number of files is one sign, not the rule: PAR-103 is one file and still needs a plan.

GOOD TO KNOW
  Plan mode blocks Claude's edits until you approve, but it is not a sandbox: Claude still runs shell commands to
  explore. Protect files that must never change with a deny rule or a hook.

RUN
  python 04_plan_or_direct/run.py     searches the small project beside it. No key needed.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEP = {"explore": 2, "plan": 3, "direct": 4}  # the step in this page that chose the mode


def files_using(needle: str) -> list[str]:
    # Step 1: Measure the size instead of guessing it: which files contain the thing the ticket is about?
    # A title such as "replace a package" sounds like one line and turns out to be four files.
    project = HERE / "project"
    return [p.relative_to(project).as_posix() for p in sorted(project.rglob("*.js"))
            if needle in p.read_text(encoding="utf-8")]


def choose(ticket: dict, files: list[str]) -> tuple[str, str]:
    """Returns (mode, reason). One sign is enough for a plan."""
    # Step 2: A question changes nothing, so there is nothing to plan. Send the search to the Explore subagent: it
    # has no Edit or Write tool, and the files it reads stay out of your conversation. It also reads, not only
    # matches: web/webhook.js sends data away too, but its address is a variable, so the search above misses it.
    if not ticket["change"]:
        return "explore", "a question, no change"

    # Step 3: Plan when a person has something to decide first, or when many files must change together. Going back
    # on an approach is cheap in a plan and expensive after four edited files.
    signs = [f"{len(files)} files change together"] if len(files) > 3 else []  # 3 is this team's number, not a rule
    signs += [f"undecided: {choice}" for choice in ticket["open_choices"]]
    if signs:
        return "plan", "\n      ".join(signs)

    # Step 4: What is left is small and clear. A plan would only repeat the ticket, so go straight to the edit
    # and let a test show that it works.
    return "direct", "one clear change, nothing to decide"


def what_to_type(mode: str, ticket: dict) -> list[str]:
    # Step 5: Write down how to start. There is no --plan flag: it is --permission-mode plan, or in most
    # sessions Shift+Tab or /plan. In a wide fullscreen terminal, newer versions open a plan sidebar for /plan
    # instead, and there Claude can still edit. The flag always gives you plan mode; the status bar confirms it.
    title = f"{ticket['id']}: {ticket['title']}"
    if mode == "plan":
        return [f'claude --permission-mode plan "{title}"']
    if mode == "explore":
        return [f'claude "Use the Explore subagent. {title}"']
    return [f'claude "{title}. Write the failing test first."']


def main() -> None:
    chosen = {}
    for ticket in json.loads((HERE / "tickets.json").read_text(encoding="utf-8")):
        files = files_using(ticket["uses"])
        mode, reason = choose(ticket, files)
        chosen[ticket["id"]] = mode
        print(f"{ticket['id']} {ticket['title']}")
        print(f"[1]   found in {len(files)} file(s): {', '.join(files)}")
        print(f"[{STEP[mode]}]   {mode}: {reason}")
        for line in what_to_type(mode, ticket):
            print(f"[5]   {line}\n")

    # Step 6: Plan mode ends when you approve the plan. Claude Code then leaves it and starts to edit, in the same
    # session, so the plan is still in context. Ask for changes to the plan as often as you need before that.
    print("[6] after a plan (" + ", ".join(t for t, m in chosen.items() if m == "plan") + "):")
    print("      read it, correct it (Ctrl+G opens it in your editor)\n      approve it: Claude leaves plan mode and edits")


if __name__ == "__main__":
    main()
