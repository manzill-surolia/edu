"""
Plan mode or direct execution: pick one for each ticket.

It measures each ticket in the code, then picks a way to start.
  - A question goes to Explore; a big or open change gets a plan.
  - A small, clear change is edited directly, with a test.

Run:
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
    # Step 1: Count the files that contain what the ticket is about.
    #   Why: measure the size instead of guessing it from the title.
    #   - "Replace a package" sounds like one line and turns out to be 4 files.
    code = [p for folder in ("src", "legacy") for p in (PROJECT / folder).rglob("*") if p.suffix in CODE]
    return sorted(p.relative_to(PROJECT).as_posix() for p in code if needle in p.read_text(encoding="utf-8"))


def choose(ticket: dict, files: list[str]) -> tuple[str, str]:
    """Returns (mode, reason). One sign is enough for a plan."""
    # Step 2: Send a question to the Explore subagent.
    #   Why: a question changes nothing, so there is nothing to plan.
    #   - Explore has no Edit or Write tool; what it reads stays out of your
    #     conversation.
    #   - It reads, not only matches: src/jobs/partner-webhook.ts sends data
    #     away too, but its address is a variable, so the search misses it.
    if not ticket["change"]:
        return "explore", "a question, no change"

    # Step 3: Plan when a person must decide first, or many files change together.
    #   Why: going back is cheap in a plan, expensive after four edited files.
    signs = [f"{len(files)} files change together"] if len(files) >= MANY else []
    signs += [f"undecided: {choice}" for choice in ticket["open_choices"]]
    if signs:
        return "plan", "\n      ".join(signs)

    # Step 4: Edit directly when the change is small and clear.
    #   Why: a plan would only repeat the ticket.
    #   - A test shows that the edit works.
    return "direct", "one clear change, nothing to decide"


def what_to_type(mode: str, ticket: dict) -> str:
    # Step 5: Write down the command that starts the session.
    #   Why: it is easy to get wrong: there is no --plan flag.
    #   - Plan mode is --permission-mode plan, or Shift+Tab or /plan in most
    #     sessions. In a wide fullscreen terminal, newer versions open a
    #     plan sidebar for /plan instead, and there Claude can still edit.
    #   - The flag always gives you plan mode; the status bar confirms it.
    title = f"{ticket['id']}: {ticket['title']}"
    if mode == "plan":
        return f'claude --permission-mode plan "{title}"'
    if mode == "explore":
        return f'claude "Use the Explore subagent. {title}"'
    return f'claude "{title}. Write the failing test first."'


def after_the_plan(planned: list[str]) -> str:
    # Step 6: Approve the plan to leave plan mode and start editing.
    #   Why: the same session goes on, so the plan is still in context.
    #   - Before that, ask for changes to the plan as often as you need.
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
