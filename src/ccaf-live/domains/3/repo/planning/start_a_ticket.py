"""
D3.4 · Plan first or edit now: what a ticket touches decides
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Plan mode: many files, several good ways, files that depend on each
    other, or a change that went wrong before. One sign is enough.
  - Direct execution: a small, clear change, such as one check in the
    function that the stack trace names.
  - Both belong together: a plan first, then direct execution that
    follows it.
  - The Explore subagent does a search with a lot of output, and only
    its summary comes back.

KEY IDEAS
  - Ask what a wrong start costs. A plan is corrected with a sentence.
    Six changed files are not.
  - Distractor: "start with the riskiest file and plan when a test
    fails". Wrong: the ticket already says that it went wrong twice.
  - Distractor: "edit at once, with very exact instructions". Wrong:
    for those you would have to know the design, and nobody does yet.
  - Distractor: "plan mode keeps a big search out of the conversation".
    Wrong: it decides when files change. The subagent keeps it out.
  - Distractor: "plan everything, to be safe". Wrong: for one clear
    line, the plan only repeats the ticket.

RUN
  python -m planning.start_a_ticket          scripted replies, no key
  python -m planning.start_a_ticket --live   real Claude does all four
                                             tickets, on a copy in
                                             memory
"""

from __future__ import annotations

import re
import textwrap
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from posixpath import basename

from backend import store
from claude_code.files import PROJECT, in_git
from claude_code.globs import matches
from claude_code.tools import copy_of_the_shop
from commands.run_a_command import Conversation, size, type_in
from planning.look import is_test, loose_ends, names, needs_package, touched, used_together, without_test
from planning.plan_mode import PlanSession

MANY = 5  # files that change together. This team's number, not a rule of Claude Code
READ_HERE = 5_000  # characters. This shop is small: a real team reads far more before it needs a subagent
MAX_PLANS = 3  # after that, a person has to talk to Claude and not a program
MOMENT_PLAN = "planning/moment-to-date-fns.md"


@dataclass(frozen=True)
class Start:
    mode: str  # "plan" or "direct"
    signs: list[str]  # why it is a plan
    files: list[str]
    explore: bool  # does a subagent do the reading?


def choose(ticket: dict, files: dict[str, str]) -> Start:
    # Step 2: Look at the ticket and at the code before the first edit. Each of these signs means that a wrong start is
    # expensive, and one is enough for a plan. Without a sign, a plan would only repeat the ticket.
    paths = touched(ticket, files)
    use = Counter(needs_package(files, ticket["imports"]).values()) if "imports" in ticket else {}
    together = used_together({path: files[path] for path in paths})
    signs = [f"{len(paths)} files belong together"] if len(paths) >= MANY else []
    signs += [f"they share {len(together)} values"] if together else []
    signs += [f"{ticket['imports']}: " + ", ".join(f"{n} {how}" for how, n in sorted(use.items()))] if len(use) > 1 else []
    signs += [f"{len(ticket['ways'])} ways, none is chosen"] if len(ticket["ways"]) > 1 else []
    signs += [f"before: {ticket['tried']}"] if ticket["tried"] else []

    much = sum(len(files[path]) for path in paths) > READ_HERE
    return Start("plan" if signs else "direct", signs, paths, much)


def request(ticket: dict, start: Start) -> str:
    """What to type. A real session gets it after `claude --permission-mode plan`, or `acceptEdits`."""
    return f"{ticket['id']}: {ticket['title']}. {ticket['text']}" + (" Let the Explore subagent do the reading." if start.explore else "")


def edit_now(client, text: str) -> tuple[Conversation, str]:
    # Step 3: Direct execution. The mode is "accept edits", so Claude changes the file and its test in one go, and you
    # read the result. That is right when the ticket names the place and the answer. Then there is nothing to decide.
    talk = Conversation(in_git(), accept_edits=True)
    return talk, type_in(client, talk, text)


@dataclass
class Review:
    """Whoever sits at the approval prompt. Code compares the plan with the shop, and the answer to a good plan is fixed."""
    must: list[str]  # what the plan has to name: paths, or functions
    what: str  # "files", for the output
    yes: str
    start_now: bool = True  # False: the plan is good, and the work begins on another day
    say: Callable[[str], None] = print
    seen: int = 0

    def __call__(self, plan: str) -> tuple[bool, str]:
        # Step 5: Compare the plan with the code while nothing has changed. A hole costs one sentence now. "No, keep
        # planning" leaves the session in plan mode, and Claude corrects the plan. A yes ends plan mode.
        self.seen += 1
        holes = [word for word in self.must if not names(plan, word)]
        if not holes:
            answer = self.yes
        elif self.seen < MAX_PLANS:
            answer = f"No, keep planning. The plan says nothing about {', '.join(holes)}."
        else:
            answer = "No. Stop here and end your turn. We have to talk about it."
        self.say(f"[5] plan {self.seen} names {len(self.must) - len(holes)} of {len(self.must)} {self.what}")
        if not holes and (way := re.search(r"^\W*(Way \w\b.*)", plan, re.M)):
            self.say(f"      {way[1]}")
        self.say(textwrap.fill(f"      answer: {answer}", 58, subsequent_indent=" " * 14, break_long_words=False, break_on_hyphens=False))
        return self.start_now and not holes, answer


def changed(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))


def check(plan: str, before: dict[str, str], after: dict[str, str]) -> list[str]:
    # Step 6: After the plan comes direct execution, and the plan is the measure for it. Did a file change that the plan
    # doesn't name? Is a loose end left? This holds in the same session, and also for a later one that does one step of a
    # plan in git.
    paths = changed(before, after)
    surprises = [f"{path} changed, and the plan doesn't name it" for path in paths if not names(plan, path)]
    return (surprises if paths else ["nothing has changed"]) + loose_ends(before, after)


def one_step(path: str, number: int) -> tuple[str, str]:
    """(the whole plan, the text of one step) from a plan in git. The comment at the top is for people."""
    plan = re.sub(r"^<!--.*?-->\n", "", (PROJECT / path).read_text(encoding="utf-8"), flags=re.S)
    found = re.search(rf"^## Step {number}:.*?(?=^## |\Z)", plan, re.S | re.M)
    if not found:
        raise ValueError(f"{path} has no step {number}")
    return plan, found[0]


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.monday import LATER, SCRIPT, START_WITH_CARD, WHO, YES
    from explain import explained

    say = explained({
        1: "The edit comes first. Do the other files still get what they need from this one?",
        2: "Look before the first edit. Each sign means that a wrong start is expensive. One is enough for a plan.",
        3: "No sign, so there is nothing to decide. Claude edits at once, and the change is small enough to read.",
        4: "In plan mode the program refuses an edit. It isn't left to Claude or to the prompt.",
        5: "Compare the plan with the code. A hole costs one sentence now, and a lot of work later.",
        6: "Now Claude edits, and the plan is the measure: which files changed, and is a loose end left?",
        7: "Plan mode doesn't keep out what Claude reads. The Explore subagent does: only its answer comes back.",
    })
    client, shop = get_client(SCRIPT), copy_of_the_shop()

    tickets = {number: store.ticket(number) for number in store.TICKETS}
    starts = {number: choose(ticket, shop) for number, ticket in tickets.items()}

    def result(talk: Conversation, answer: str) -> str:
        paths = changed(shop, talk.files)
        early = f"\n      Claude did not finish: {answer}" if answer.startswith("[stopped") else ""
        tests = sum(map(is_test, paths))
        what = f": {basename(paths[0])}" if len(paths) == 1 else f", {tests} of them tests" if tests > 1 else ", 1 of them a test" if tests else ""
        return f"{len(paths)} file{'s' * (len(paths) != 1)} changed{what}{early}"

    def listed(findings: list[str], nothing: str = "no surprise and no loose end") -> str:
        lines = [textwrap.fill(line, 58, initial_indent="      - ", subsequent_indent=" " * 8) for line in findings]
        return "\n".join(lines) or f"      {nothing}"

    def plan_first(number: str, review: Review) -> tuple[PlanSession, str]:
        talk = PlanSession(in_git(), client=client, review=review, log=say)
        answer = talk.start(request(tickets[number], starts[number]))
        if LIVE:  # a real plan is worth reading
            print(textwrap.indent(talk.plans[-1] if talk.plans else "Claude showed no plan", "      | "))
        return talk, answer

    print(f"BEFORE: {WHO} takes QB-252 and types\n" + textwrap.fill(f'"{START_WITH_CARD}"', 58, initial_indent=" " * 6, subsequent_indent=" " * 7) + "\n")
    talk, answer = edit_now(client, f"{request(tickets['QB-252'], starts['QB-252'])}\n\n{START_WITH_CARD}")
    say(f"[1] {result(talk, answer)}\n" + listed(loose_ends(shop, talk.files), "no loose end"))

    print("\nAFTER: first a look at the tickets and the code\n")
    for number, start in starts.items():
        say(f"[2] {number} {tickets[number]['title']}")
        for sign in start.signs or [f"files: {len(start.files)}, and nothing to decide"]:
            print(textwrap.fill(sign, 58, initial_indent=" " * 6, subsequent_indent=" " * 8, break_on_hyphens=False))
        print("      -> " + ("plan mode" if start.mode == "plan" else "edit now") + (", and Explore does the reading" if start.explore else ""))

    talk, answer = edit_now(client, request(tickets["QB-251"], starts["QB-251"]))
    say(f"\n[3] QB-251: {result(talk, answer)}")

    say("\n[4] QB-252: plan mode is on")
    talk, answer = plan_first("QB-252", Review(starts["QB-252"].files, "files", YES, say=say))
    say(f"[6] {result(talk, answer)}\n" + listed(check(talk.plans[-1] if talk.plans else "", shop, talk.files)))
    then, now = ({p: files[p] for p in files if matches(tickets["QB-252"]["in"], p)} for files in (shop, talk.files))
    print(f"      values that files share: {len(used_together(then))} before, {len(used_together(now))} now\n"
          f"      functions without a test: {len(without_test(then, list(then)))} before, {len(without_test(now, list(now)))} now")

    plan, step = one_step(MOMENT_PLAN, 1)
    talk, answer = edit_now(client, f"Do step 1 of this plan and nothing else.\n\n{plan}")
    say(f"\n[6] QB-253, step 1 of its plan: {result(talk, answer)}\n" + listed(check(step, shop, talk.files)))
    print(f"      files that need moment: {len(starts['QB-253'].files)} before, {len(needs_package(talk.files, 'moment'))} now")

    say("\n[7] QB-254: plan mode, and Explore reads")
    functions = without_test(shop, starts["QB-254"].files)
    talk, answer = plan_first("QB-254", Review(functions, "functions without a test", LATER, start_now=False, say=say))
    print(f"      Explore's messages: {sum(map(size, talk.forks)):,} characters\n"
          f"      its answer, for the conversation: {sum(size(fork[-1:]) for fork in talk.forks):,}\n"
          f"      {result(talk, answer)}")


if __name__ == "__main__":
    main()
