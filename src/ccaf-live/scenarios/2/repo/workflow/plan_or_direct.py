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

#   Bad practice: judging a ticket by its title, such as "replace the request package": it touches 4 files, and the model starts editing without a plan.

# files_using(): finds the code files in src/ and legacy/ that contain the needle, as paths from the project's root.
#   def files_using(...)  makes a function with this name; main() and
#                         tests/test_plan_or_direct.py run it
#   needle: str           input: the text to look for: from "request"
#   -> list[str]          returns the files, sorted: ["src/api/quotes.ts"]
def files_using(needle: str) -> list[str]:
    # Step 1:

    # We start an empty list for the code files.
    code = []

    # We go through the two folders, src and legacy, one at a time.
    for folder in ("src", "legacy"):
        # rglob("*") finds every file in the folder (PROJECT / folder) and in the folders inside it.
        for path in (PROJECT / folder).rglob("*"):
            # If the file's suffix is in CODE (.ts, .tsx, .js), we keep it; any other file is left out.
            if path.suffix in CODE:
                code.append(path)

    # We start an empty list for the files that contain the needle.
    found = []

    # We go through the code files one at a time.
    for path in code:
        # We read the file's text with read_text.
        text = path.read_text(encoding="utf-8")

        # If the needle, such as the import line from "request" for PAR-102, is not in the text, this file doesn't take part in the change: continue goes on to the next one.
        if needle not in text:
            continue

        # We make the file's path from the project's root: src/shared/http.ts.
        relative = path.relative_to(PROJECT)

        # We add it as text, with / between the folders (as_posix()), on every system.
        found.append(relative.as_posix())

    # We return the files sorted by name, so the run prints them in the same order every time.
    return sorted(found)


#   Good practice: send questions that change no code to the Explore subagent: it is read-only, reads for meaning, and keeps the files it opens out of your context.

#   Bad practice: asking such a question in your main session, or with a text search: the files read fill your context, and a search misses what only reading finds.

# choose(): picks the mode to start a ticket in, and says why; one sign is enough for a plan.
#   def choose(...)     makes a function with this name; main() and
#                       tests/test_plan_or_direct.py run it
#   ticket: dict        input: a ticket from demo/tickets.json:
#                       {"id": "PAR-103", "change": True, ...}
#   files: list[str]    input: the files that use it: ["src/api/quotes.ts"]
#   -> tuple[str, str]  returns the mode and the reason:
#                       "plan", "undecided: in memory or in Redis ..."
def choose(ticket: dict, files: list[str]) -> tuple[str, str]:
    # Step 2:

    # If the ticket asks for no change (not ticket["change"]), it is a question, so we return "explore" and the reason: there is nothing to plan or edit.
    if not ticket["change"]:
        return "explore", "a question, no change"

    #   Good practice: start in plan mode whenever a change has an open design choice or spans many files, and settle the choice in the plan before any file is edited.

    #   Bad practice: letting the model edit before anyone has chosen between callbacks and async/await: a change of mind later means undoing edits in four files.

    # Step 3:

    # If MANY files or more change (len(files) >= MANY, 4 here), the first sign says how many change together: so many edits are best agreed on first.
    if len(files) >= MANY:
        signs = [f"{len(files)} files change together"]
    else:
        # If not, signs starts empty.
        signs = []

    # We add (+=) one sign for each open choice in ticket["open_choices"], such as "in memory or in Redis": a decision a person makes before any edit (the brackets are a short for loop).
    signs += [f"undecided: {choice}" for choice in ticket["open_choices"]]

    # If there is any sign at all, we return "plan", and the signs, joined one per line, are the reason the run prints.
    #   "plan"             the mode
    #   "...".join(signs)  the signs, each on a line of its own, after a
    #                      line break and six spaces
    if signs:
        return "plan", "\n      ".join(signs)

    #   Good practice: edit directly when a change is small and nothing is left to decide, and ask the model to write the failing test first, so you can see when it works.

    #   Bad practice: using plan mode for a one-check fix: the plan only repeats the ticket, and you spend a round of reading and approving for nothing.

    # Step 4:

    # No question and no sign: a small, clear change, so we return "direct" and the reason.
    return "direct", "one clear change, nothing to decide"


#   Good practice: start a planning session with claude --permission-mode plan, and check that the status bar shows plan mode before the model begins.

#   Bad practice: assuming plan mode is on without looking: one Shift+Tab too few leaves you in auto-accept edits, where Claude Code changes files without asking.

# what_to_type(): the claude command to type for the chosen mode and one ticket.
#   def what_to_type(...)  makes a function with this name; main() and
#                          tests/test_plan_or_direct.py run it
#   mode: str              input: the mode choose() picked: "plan"
#   ticket: dict           input: one ticket: {"id": "PAR-102", ...}
#   -> str                 returns the command, as text
def what_to_type(mode: str, ticket: dict) -> str:
    # Step 5:

    # An f-string puts the ticket's id and title together, such as "PAR-102: ...".
    title = f"{ticket['id']}: {ticket['title']}"

    # If the mode is "plan", --permission-mode plan starts the session in plan mode, where the model reads and plans but doesn't edit until you approve.
    if mode == "plan":
        return f'claude --permission-mode plan "{title}"'

    # If the mode is "explore", the first message asks for the Explore subagent by name.
    if mode == "explore":
        return f'claude "Use the Explore subagent. {title}"'

    # Otherwise the mode is "direct": a normal session, asked to write the failing test before the fix.
    return f'claude "{title}. Write the failing test first."'


#   Good practice: read and correct the plan before you approve it, then let the model implement it in the same session, so the plan and all it read stay in context.

#   Bad practice: approving a plan unread, or implementing it in a new session: the first lets mistakes through, the second loses the investigation behind the plan.

# after_the_plan(): what to do once the planned tickets have their plans.
#   def after_the_plan(...)  makes a function with this name; main() runs it
#   planned: list[str]       input: the tickets that got a plan:
#                            ["PAR-102", "PAR-103"]
#   -> str                   returns the steps, on three lines
def after_the_plan(planned: list[str]) -> str:
    # Step 6:

    # We join the planned tickets with ", ": "PAR-102, PAR-103".
    tickets = ", ".join(planned)

    # We return one text: the planned tickets, then the steps: read the plan, correct it (Ctrl+G opens it in your editor), approve it.
    return (f"after a plan ({tickets}):\n      read it, correct it (Ctrl+G opens it in your editor)\n"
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
