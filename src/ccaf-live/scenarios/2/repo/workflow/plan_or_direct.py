"""
S2.4 · Plan mode or direct execution
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Plan mode: large changes, several valid approaches, architecture
    decisions, many files. Claude reads and proposes; you approve before
    it edits.
  - Direct execution: a small change with a clear scope, such as one
    check in one function.
  - Explore subagent: a search that produces a lot of output, so that
    only the summary reaches your conversation.

KEY IDEAS
  - The number of files is one sign, not the rule: PAR-103 is one file
    and still needs a plan, because two decisions are open.
  - Plan mode blocks Claude's edits until you approve, but it is not a
    sandbox: Claude still runs shell commands to explore. Protect files
    that must never change with a deny rule or a hook.
  - Distractor: "start directly and switch to plan mode if it gets
    complicated". Wrong when the ticket already says it is complicated:
    that means rework.
  - Distractor: "direct execution with long, detailed instructions".
    Wrong: you would have to know the right structure before anyone has
    read the code.
  - Distractor: "always plan first, to be safe". Wrong: for one clear
    change the plan only repeats the ticket.

RUN
  python -m workflow.plan_or_direct   searches src/ and legacy/ for four
                                      tickets and never calls Claude
"""

from __future__ import annotations

import json
from pathlib import Path

from explain import explained

PROJECT = Path(__file__).resolve().parents[1]
CODE = (".ts", ".tsx", ".js")
MANY = 4  # files that must change together: this team's number, not a rule
STEP = {"explore": 2, "plan": 3, "direct": 4}  # the step in this page that chose the mode


def files_using(needle: str) -> list[str]:
    # Step 1: Measure the size instead of guessing it: which files contain the thing the ticket is about?
    # A title such as "replace a package" sounds like one line and turns out to be four files.
    code = [p for folder in ("src", "legacy") for p in (PROJECT / folder).rglob("*") if p.suffix in CODE]
    return sorted(p.relative_to(PROJECT).as_posix() for p in code if needle in p.read_text(encoding="utf-8"))


def choose(ticket: dict, files: list[str]) -> tuple[str, str]:
    """Returns (mode, reason). One sign is enough for a plan."""
    # Step 2: A question changes nothing, so there is nothing to plan. Send the search to the Explore subagent: it has
    # no Edit or Write tool, and the files it reads stay out of your conversation. It also reads, not only matches:
    # src/jobs/partner-webhook.ts sends data away too, but its address is a variable, so the search above misses it.
    if not ticket["change"]:
        return "explore", "a question, no change"

    # Step 3: Plan when a person has something to decide first, or when many files must change together. Going back
    # on an approach is cheap in a plan and expensive after four edited files.
    signs = [f"{len(files)} files change together"] if len(files) >= MANY else []
    signs += [f"undecided: {choice}" for choice in ticket["open_choices"]]
    if signs:
        return "plan", "\n      ".join(signs)

    # Step 4: What is left is small and clear. A plan would only repeat the ticket, so go straight to the edit
    # and let a test show that it works.
    return "direct", "one clear change, nothing to decide"


def what_to_type(mode: str, ticket: dict) -> str:
    # Step 5: Write down how to start. There is no --plan flag: it is --permission-mode plan, or in most
    # sessions Shift+Tab or /plan. In a wide fullscreen terminal, newer versions open a plan sidebar for /plan
    # instead, and there Claude can still edit. The flag always gives you plan mode; the status bar confirms it.
    title = f"{ticket['id']}: {ticket['title']}"
    if mode == "plan":
        return f'claude --permission-mode plan "{title}"'
    if mode == "explore":
        return f'claude "Use the Explore subagent. {title}"'
    return f'claude "{title}. Write the failing test first."'


def after_the_plan(planned: list[str]) -> str:
    # Step 6: Plan mode ends when you approve the plan. Claude Code then leaves it and starts to edit, in the same
    # session, so the plan is still in context. Ask for changes to the plan as often as you need before that.
    return (f"after a plan ({', '.join(planned)}):\n      read it, correct it (Ctrl+G opens it in your editor)\n"
            "      approve it: Claude leaves plan mode and edits")


def main() -> None:
    say = explained({
        1: "Measure the size instead of guessing it. A ticket that sounds like one line can touch many files.",
        2: "There is nothing to plan here. The Explore subagent searches, and the files it reads stay out of your conversation.",
        3: "Many files or an open decision: plan first. Changing the approach is cheap in a plan and expensive after the edits.",
        4: "A plan would only repeat this ticket, so Claude edits right away. A test then shows whether the change works.",
        5: "The command to type. For a plan the flag is --permission-mode plan; a flag named --plan doesn't exist.",
        6: "Ask for changes to a plan as often as you need. The edits follow in the same session, so Claude still has the plan.",
    })
    tickets = json.loads((PROJECT / "demo" / "tickets.json").read_text(encoding="utf-8"))
    planned = []
    for ticket in tickets:
        files = files_using(ticket["uses"])
        mode, reason = choose(ticket, files)
        planned += [ticket["id"]] if mode == "plan" else []
        print(f"{ticket['id']} {ticket['title']}")
        say(f"[1]   found in {len(files)} file(s):\n      " + "\n      ".join(files))
        say(f"[{STEP[mode]}]   {mode}: {reason}")
        say(f"[5]   {what_to_type(mode, ticket)}\n")
    say(f"[6] {after_the_plan(planned)}")


if __name__ == "__main__":
    main()
