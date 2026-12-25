"""
The portal desk: search first, read little, change one place.

Claude works on a copy of the claims portal with small built-in tools.
  - The prompt's rules say how to look and how to change something.
  - The portal's tests show whether the change works.

Run:
  python -m builtin.portal_desk          scripted replies, no key
  python -m builtin.portal_desk --live   real Claude (key in .env)
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass

from agent.loop import Run, run_agent
from builtin.rules import JOB, RULES
from builtin.story import Story, tests_say, text_of
from builtin.toolbox import TOOLS, Toolbox, places
from builtin.working_copy import WorkingCopy
from roles.team import fitted

LOOK = ("Grep", "Glob", "Read")  # enough for a question: nothing here can change a file
WORK = tuple(tool["name"] for tool in TOOLS)
MOST_ROUNDS = 25

# Names for the types below, from the inside out.
# One call of a flow, with its file: ("open_claim", "portal/records.py")
Called = tuple[str, str]

# A flow: the calls that a function makes, in their order.
Flow = list[Called]


@dataclass
class Job:
    """One request, done on a copy of its own. What counts is in the calls and in the copy, not in the answer."""
    run: Run
    copy: WorkingCopy

    def opened(self) -> list[str]:
        """The files that were read, each once."""
        return list(dict.fromkeys(call.input["file_path"] for call in self.run.calls if call.name == "Read" and not call.result["isError"]))

    def characters(self) -> int:
        """How much text the tools have sent to Claude."""
        return sum(len(text_of(call)) for call in self.run.calls)

    def came_up(self, files: list[str]) -> list[str]:
        """The ones of these files that a Grep or a Read had shown before the first change."""
        first_edit = next((i for i, call in enumerate(self.run.calls) if call.name in ("Edit", "Write") and not call.result["isError"]),
                          len(self.run.calls))
        shown = " ".join(call.input["file_path"] if call.name == "Read" else text_of(call)
                         for call in self.run.calls[:first_edit] if call.name in ("Grep", "Read") and not call.result["isError"])
        return [name for name in files if name in shown]


def work(client, request: str, *, rules: str = RULES, names: tuple[str, ...] = WORK) -> Job:
    """One request in a conversation of its own, with the tools that it needs and no others."""
    copy = WorkingCopy()
    tools = [fitted(tool, names) for tool in TOOLS if tool["name"] in names]
    run = run_agent(client, request, system=f"{JOB}\n\n{rules}", tools=tools, call_tool=Toolbox(copy, names).call_tool,
                    max_rounds=MOST_ROUNDS)
    return Job(run, copy)


def steps_right(answer: str, flow: Flow) -> bool:
    """Does the answer name every step with its file, in this order? It may say more, such as what a step calls itself."""
    named = re.findall(r"(\w+)\W+(portal/\w+\.py)", answer)
    return list(dict.fromkeys(step for step in named if step in flow)) == flow


def shortest_anchor(text: str, number: int) -> int:
    """How many lines have to go along with line `number`, itself included, until the piece is in the text only once."""
    lines = text.splitlines(True)
    # Try every piece from line `start` up to line `end` that holds line `number`; places() counts where it is.
    sizes = []
    for start in range(number):
        for end in range(number, len(lines) + 1):
            if places(text, "".join(lines[start:end])) == 1:
                sizes.append(end - start)
    return min(sizes)


def main() -> None:
    from builtin.old_rules import ONE_SEARCH, READ_ALL
    from claude_env import LIVE, get_client
    from demo.portal_jobs import FLOW, HELPER, ISSUE, QUESTION, SLIP, USERS, WISH, scripted_claude
    from explain import explained

    say = explained({
        1: "The text of every file goes to Claude. Most of it has nothing to do with the question.",
        2: "Grep finds the first function. What it calls says which file to read next.",
        3: "One search shows only the users that write this name. A second name is easy to miss.",
        4: "Glob shows where the program is. Grep stays in there, then looks for the other names too.",
        5: "Two letters have the same line. Edit doesn't guess which one is meant.",
        6: "Together with a line next to it, the text is there once. Then Bash runs the tests.",
        7: "The slips are equal, so no short text is there once. Read the file, then Write all of it.",
    })
    client = get_client([scripted_claude] * 60)  # the scripted stand-in answers whatever the code sends
    who = "Claude" if LIVE else "scripted"

    def cost(job: Job) -> str:
        return (f"  opened: {len(job.opened())} of {len(job.copy.original)} files, {job.characters():,} characters came back\n"
                f"  the answer ({who}): {'right' if steps_right(job.run.answer, FLOW) else 'not right'}, {len(FLOW)} steps")

    def changed(job: Job) -> None:
        lines = job.copy.changes() or ["nothing"]
        print("  what changed:", *lines, sep="\n    " if len(lines) > 1 else " ")

    def outcome(job: Job) -> None:
        print(f"  found before the change: {len(job.came_up(USERS))} of the {len(USERS)} files that use {HELPER}()")
        changed(job)
        print(f"  the portal's tests: {tests_say(*job.copy.check())}")

    def heading(request: str) -> None:
        print(f"THE REQUEST: {request}")

    story = Story()
    heading(QUESTION)
    print("\nBEFORE, every file first")
    job = work(client, QUESTION, rules=READ_ALL, names=LOOK)
    say(f'[1] the rule: "{READ_ALL}"')
    print(cost(job))

    print("\nAFTER, search first, then follow the calls")
    job = work(client, QUESTION, names=LOOK)
    for _, line in story.told(job.run, most=0):
        say(f"[2] {line}")
    print(cost(job))

    print()
    heading(ISSUE)
    print(f"  the portal's tests at the start: {tests_say(*WorkingCopy().check())}")
    print("\nBEFORE, one search and a quick change")
    job = work(client, ISSUE, rules=ONE_SEARCH)
    for _, line in story.told(job.run):
        say(f"[3] {line}")
    print(f'  its answer: "{textwrap.shorten(job.run.answer, 118, placeholder=" ...")}"')
    outcome(job)

    print("\nAFTER, every name first, then the change")
    job = work(client, ISSUE)
    for call, line in story.told(job.run):
        say(f"[{4 if call.name in LOOK else 5 if call.name == 'Edit' and call.result['isError'] else 6}] {line}")
    outcome(job)

    print()
    heading(WISH)
    job = work(client, WISH)
    slip = job.copy.original[SLIP]
    for _, line in story.told(job.run):
        say(f"[7] {line}")
    last = len(slip.splitlines())
    print(f"  the shortest text with this line that is there only once: {shortest_anchor(slip, last)} of the {last} lines")
    changed(job)
    if not LIVE:
        print("\nClaude's part is scripted. Add --live to see how Claude looks around in this code.")


if __name__ == "__main__":
    main()
