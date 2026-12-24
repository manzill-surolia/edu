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


#   Good practice: count the files a change touches before you choose plan mode or direct editing, because a short ticket title can hide a change across many files.

#   Bad practice: judging a ticket by its title, such as "replace the request package": it touches 4 files, and Claude starts editing without a plan.

def files_using(needle: str) -> list[str]:
    # Step 1:

    code = [p for folder in ("src", "legacy") for p in (PROJECT / folder).rglob("*") if p.suffix in CODE]
    # The files that contain the needle, such as the import line from "request" for PAR-102, as paths from the project's root.
    return sorted(p.relative_to(PROJECT).as_posix() for p in code if needle in p.read_text(encoding="utf-8"))


#   Good practice: send questions that change no code to the Explore subagent: it is read-only, reads for meaning, and keeps the files it opens out of your context.

#   Bad practice: asking such a question in your main session, or with a text search: the files read fill your context, and a search misses what only reading finds.

def choose(ticket: dict, files: list[str]) -> tuple[str, str]:
    """Returns (mode, reason). One sign is enough for a plan."""
    # Step 2:

    if not ticket["change"]:
        return "explore", "a question, no change"

    #   Good practice: start in plan mode whenever a change has an open design choice or spans many files, and settle the choice in the plan before any file is edited.

    #   Bad practice: letting Claude edit before anyone has chosen between callbacks and async/await: a change of mind later means undoing edits in four files.

    # Step 3:

    signs = [f"{len(files)} files change together"] if len(files) >= MANY else []
    # Each open choice in the ticket, such as "in memory or in Redis", is a decision a person makes before any edit.
    signs += [f"undecided: {choice}" for choice in ticket["open_choices"]]
    # Any sign at all means a plan, and the signs are the reason the run prints.
    if signs:
        return "plan", "\n      ".join(signs)

    #   Good practice: edit directly when a change is small and nothing is left to decide, and ask Claude to write the failing test first, so you can see when it works.

    #   Bad practice: using plan mode for a one-check fix: the plan only repeats the ticket, and you spend a round of reading and approving for nothing.

    # Step 4:

    return "direct", "one clear change, nothing to decide"


#   Good practice: start a planning session with claude --permission-mode plan, and check that the status bar shows plan mode before Claude begins.

#   Bad practice: assuming plan mode is on without looking: one Shift+Tab too few leaves you in auto-accept edits, where Claude changes files without asking.

def what_to_type(mode: str, ticket: dict) -> str:
    # Step 5:

    title = f"{ticket['id']}: {ticket['title']}"
    # plan: the session starts in plan mode, where Claude reads and plans but doesn't edit until you approve.
    if mode == "plan":
        return f'claude --permission-mode plan "{title}"'
    # explore: the first message asks for the Explore subagent by name.
    if mode == "explore":
        return f'claude "Use the Explore subagent. {title}"'
    # direct: a normal session, asked to write the failing test before the fix.
    return f'claude "{title}. Write the failing test first."'


#   Good practice: read and correct the plan before you approve it, then let Claude implement it in the same session, so the plan and all it read stay in context.

#   Bad practice: approving a plan unread, or implementing it in a new session: the first lets mistakes through, the second loses the investigation behind the plan.

def after_the_plan(planned: list[str]) -> str:
    # Step 6:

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
