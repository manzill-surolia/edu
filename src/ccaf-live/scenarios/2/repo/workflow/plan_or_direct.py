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
    # Step 1: Measure each ticket to know when to use plan mode vs direct execution: count the files it touches.
    #
    #   A title can mislead: "Replace the deprecated request package with fetch" sounds like one line, but the package is imported in 4 files under src/jobs/ and src/shared/. Searching the code for what the ticket is about turns a guess into a number.
    #
    #   Good practice: count the files a change touches before you choose plan mode or direct editing, because a short ticket title can hide a change across many files.
    #   Bad practice: judging a ticket by its title, such as "replace the request package": it touches 4 files, and Claude starts editing without a plan.
    #
    #   So each ticket in demo/tickets.json names the text to look for, and the code under src/ and legacy/ is searched for it: files_using(needle).
    # Every .ts, .tsx and .js file (CODE) under src/, the app, and legacy/, the old feed.
    code = [p for folder in ("src", "legacy") for p in (PROJECT / folder).rglob("*") if p.suffix in CODE]
    # The files that contain the needle, such as the import line from "request" for PAR-102, as paths from the project's root.
    return sorted(p.relative_to(PROJECT).as_posix() for p in code if needle in p.read_text(encoding="utf-8"))


def choose(ticket: dict, files: list[str]) -> tuple[str, str]:
    """Returns (mode, reason). One sign is enough for a plan."""
    # Step 2: Send a question to the Explore subagent for isolating verbose discovery output.
    #
    #   PAR-104 asks "Which code sends data to other companies?": nothing changes, so there is nothing to plan. Explore has no Edit or Write tool, reads the files in its own context and hands back a short report, so the many files it opens stay out of your conversation. It reads, not only matches: src/jobs/partner-webhook.ts sends data away too, but its address is a variable that a search for https:// misses.
    #
    #   Good practice: send questions that change no code to the Explore subagent: it is read-only, reads for meaning, and keeps the files it opens out of your context.
    #   Bad practice: asking such a question in your main session, or with a text search: the files read fill your context, and a search misses what only reading finds.
    #
    #   So a ticket that changes nothing goes to Explore, before its size is weighed: choose(ticket, files) returns "explore" for it.
    # change is false for a question, such as PAR-104 in demo/tickets.json.
    if not ticket["change"]:
        return "explore", "a question, no change"

    # Step 3: Plan first for multiple valid approaches, architectural decisions, and multi-file modifications.
    #
    #   PAR-102 is a refactoring that changes 4 files together, and nobody has decided yet whether to keep callbacks or move to async/await; PAR-103 touches one file but must choose between memory and Redis. In plan mode Claude reads and proposes without editing, so changing the approach costs a reply, not four edited files.
    #
    #   Good practice: start in plan mode whenever a change has an open design choice or spans many files, and settle the choice in the plan before any file is edited.
    #   Bad practice: letting Claude edit before anyone has chosen between callbacks and async/await: a change of mind later means undoing edits in four files.
    #
    #   So one sign is enough for a plan, MANY (4) files or more, or any open choice, and the signs become the reason: choose(ticket, files) returns "plan" with them.
    # Many files that must change together: MANY is this team's number, not a rule of Claude Code.
    signs = [f"{len(files)} files change together"] if len(files) >= MANY else []
    # Each open choice in the ticket, such as "in memory or in Redis", is a decision a person makes before any edit.
    signs += [f"undecided: {choice}" for choice in ticket["open_choices"]]
    # Any sign at all means a plan, and the signs are the reason the run prints.
    if signs:
        return "plan", "\n      ".join(signs)

    # Step 4: Edit directly: direct execution is appropriate for simple, well-scoped changes.
    #
    #   PAR-101, "Reject a delivery date in the past", is one check, found in src/api/delivery-date.ts and src/api/orders.ts, with nothing to decide. A plan would only repeat the ticket, so Claude edits right away, and a test written first shows when the edit works.
    #
    #   Good practice: edit directly when a change is small and nothing is left to decide, and ask Claude to write the failing test first, so you can see when it works.
    #   Bad practice: using plan mode for a one-check fix: the plan only repeats the ticket, and you spend a round of reading and approving for nothing.
    #
    #   So a ticket with few files and no open choice is edited directly: choose(ticket, files) returns "direct" once no sign for a plan was found.
    # No sign for a plan was found above, so the change is small and clear: Claude starts editing, test first.
    return "direct", "one clear change, nothing to decide"


def what_to_type(mode: str, ticket: dict) -> str:
    # Step 5: Write the command that starts each session, to integrate it into your development workflow.
    #
    #   The way to start is easy to get wrong, because there is no --plan flag. Plan mode is claude --permission-mode plan, or Shift+Tab or /plan inside most sessions; in a wide fullscreen terminal, newer versions open a plan sidebar for /plan instead, and there Claude can still edit. The flag always gives plan mode, and the status bar confirms it.
    #
    #   Good practice: start a planning session with claude --permission-mode plan, and check that the status bar shows plan mode before Claude begins.
    #   Bad practice: assuming plan mode is on without looking: one Shift+Tab too few leaves you in auto-accept edits, where Claude changes files without asking.
    #
    #   So each ticket gets the exact command to type, with the plan flag, the request for Explore, or a test first: what_to_type(mode, ticket).
    # The ticket's id and title, which every command passes to claude as the first message.
    title = f"{ticket['id']}: {ticket['title']}"
    # plan: the session starts in plan mode, where Claude reads and plans but doesn't edit until you approve.
    if mode == "plan":
        return f'claude --permission-mode plan "{title}"'
    # explore: the first message asks for the Explore subagent by name.
    if mode == "explore":
        return f'claude "Use the Explore subagent. {title}"'
    # direct: a normal session, asked to write the failing test before the fix.
    return f'claude "{title}. Write the failing test first."'


def after_the_plan(planned: list[str]) -> str:
    # Step 6: Approve the plan, combining plan mode for investigation with direct execution for implementation.
    #
    #   PAR-102 and PAR-103 end with a plan, which you read and correct as often as you need, in your editor with Ctrl+G. Approving it ends plan mode, and Claude starts editing in the same session, so the plan and everything it read are still in context: the plan was the investigation, the edits are the implementation.
    #
    #   Good practice: read and correct the plan before you approve it, then let Claude implement it in the same session, so the plan and all it read stay in context.
    #   Bad practice: approving a plan unread, or implementing it in a new session: the first lets mistakes through, the second loses the investigation behind the plan.
    #
    #   So the run ends with what to do after a plan, for every ticket that got one: after_the_plan(planned).
    # planned holds the ids of the tickets that choose(ticket, files) sent to plan mode.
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
