"""
Plan first or edit now: what a ticket touches decides.

Four tickets on Monday, each started the way its code calls for.
  - Signs from the code pick plan mode or direct execution.
  - An approved plan in git guides a later session, step by step.

Run:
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
MAX_PLANS = 3  # after that, a person has to talk to the model and not a program
MOMENT_PLAN = "planning/moment-to-date-fns.md"


@dataclass(frozen=True)
class Start:
    mode: str  # "plan" or "direct"
    signs: list[str]  # why it is a plan
    files: list[str]
    explore: bool  # does a subagent do the reading?


#   Good practice: look, before the first edit, for many files that share values, several valid approaches, or an earlier failed try: any one means start in plan mode.

#   Bad practice: letting the model edit at once on a change that spans files with no approach chosen: it silently picks one, and undoing it costs more than a plan.

# choose(): looks at what a ticket touches and picks how to start it.
#   def choose(...)        makes a function with this name
#   ticket: dict           input: one ticket: its id, title, text, ...
#   files: dict[str, str]  input: the shop's code, each path -> its text
#   -> Start               returns a Start: "plan" or "direct", and why
def choose(ticket: dict, files: dict[str, str]) -> Start:
    # Step 2:

    # touched(ticket, files) gives the files the ticket is about, without their tests.
    paths = touched(ticket, files)

    # We count the ways in which the files need the ticket's package.
    #   A if ... else {}    A when the ticket names a package under
    #                       "imports", else an empty dict
    #   ticket["imports"]   the package's name: "moment"
    #   needs_package(...)  each file -> how it needs the package:
    #                       "directly", "through dates.ts"
    #   .values()           only the ways, without the files
    #   Counter(...)        counts each way: {"directly": 3, ...}
    use = Counter(needs_package(files, ticket["imports"]).values()) if "imports" in ticket else {}

    # We list the values that more than one of the ticket's files uses.
    #   {path: files[path] for ...}  a new dict with only the ticket's
    #                                files: each path -> its text
    #   used_together(...)           the names of those values: "cardOk"
    together = used_together({path: files[path] for path in paths})

    # The first sign: MANY (5) files or more belong together.
    #   [A] if ... else []         a list with one line, or an empty list
    #   len(paths) >= MANY         the test: 5 files or more?
    #   f"{len(paths)} files ..."  the line: "6 files belong together"
    signs = [f"{len(paths)} files belong together"] if len(paths) >= MANY else []

    # If the files share values, that is a sign.
    #   signs += ...             adds what follows to the list of signs
    #   [A] if together else []  a line when a value is shared, else nothing
    #   f"they share ..."        the line: "they share 4 values"
    signs += [f"they share {len(together)} values"] if together else []

    # If the package is needed in more than one way, that is a sign.
    #   [A] if len(use) > 1 else []  a line for two ways or more, or none
    #   f"{ticket['imports']}: "     first the package's name: "moment: "
    #   sorted(use.items())          pairs (way, number), from a to z
    #   for how, n in ...            takes each pair apart into two names
    #   f"{n} {how}"                 one part of the line: "3 directly"
    #   ", ".join(...)               puts ", " between the parts
    signs += [f"{ticket['imports']}: " + ", ".join(f"{n} {how}" for how, n in sorted(use.items()))] if len(use) > 1 else []

    # If the ticket names more than one way to do it, and none is chosen, that is a sign too.
    #   ticket["ways"]               the ticket's ways: "one reducer", ...
    #   [A] if len(...) > 1 else []  a line for two ways or more, or none
    #   f"{len(...)} ways, ..."      the line: "3 ways, none is chosen"
    signs += [f"{len(ticket['ways'])} ways, none is chosen"] if len(ticket["ways"]) > 1 else []

    # An earlier try that failed is the last sign.
    #   ticket["tried"]     what went wrong before; "" when nothing did
    #   [A] if ... else []  an empty text counts as false: nothing is added
    #   f"before: ..."      "before: gift cards stopped working, twice"
    signs += [f"before: {ticket['tried']}"] if ticket["tried"] else []

    # much is True when there is a lot to read: then a subagent does the reading.
    #   len(files[path])   the number of characters in one file's text
    #   for path in paths  goes through the ticket's files
    #   sum(...)           adds the numbers up
    #   > READ_HERE        True when the sum is above 5,000
    much = sum(len(files[path]) for path in paths) > READ_HERE

    # We return the choice as a Start object.
    #   "plan" if signs else "direct"  "plan" with any sign, else "direct"
    #   signs                          why: the lines collected above
    #   paths                          the files that the ticket touches
    #   much                           True when a subagent should read
    return Start("plan" if signs else "direct", signs, paths, much)


def request(ticket: dict, start: Start) -> str:
    """What to type. A real session gets it after `claude --permission-mode plan`, or `acceptEdits`."""
    return f"{ticket['id']}: {ticket['title']}. {ticket['text']}" + (" Let the Explore subagent do the reading." if start.explore else "")


#   Good practice: let the model edit straight away when the bug's place and its fix are already known, then read the small diff it made.

#   Bad practice: putting every small fix through plan mode: a round of reading and approval with nothing left to decide only slows simple work.

# edit_now(): starts a ticket with direct edits, without a plan.
#   def edit_now(...)            makes a function with this name
#   client                       the connection to the model
#   text: str                    input: the ticket, as it is typed in
#   -> tuple[Conversation, str]  returns two things: the conversation,
#                                and the model's answer
def edit_now(client, text: str) -> tuple[Conversation, str]:
    # Step 3:

    # We start a conversation in which edits in the project run without a question.
    #   in_git()           the Markdown files that a clone has: CLAUDE.md,
    #                      the rules, the commands
    #   Conversation(...)  makes the conversation, with a copy of the shop
    #   accept_edits=True  turns the permission mode "accept edits" on
    talk = Conversation(in_git(), accept_edits=True)

    # We send the ticket, and return the conversation with the model's answer.
    #   type_in(client, talk, text)  types the text into the conversation:
    #                                the model reads, edits and answers
    #   return talk, ...             gives back two things at once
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

    #   Good practice: check that the plan names every file you know is involved before you approve it: a missing file costs a sentence now, and rework after the edits.

    #   Bad practice: approving the first plan because it reads well: here it left out gift-card.ts, the file that had broken twice, and the edits would have missed it.

    # __call__(): lets a Review be called like a function, with a plan.
    #   def __call__(...)    the name Python looks for when code says
    #                        review(plan)
    #   self                 the Review object, with what a plan must name
    #   plan: str            input: the plan's text, in Markdown
    #   -> tuple[bool, str]  returns two things: approved or not, and
    #                        the answer
    def __call__(self, plan: str) -> tuple[bool, str]:
        # Step 5:

        # We count this plan in self.seen (+= 1).
        self.seen += 1

        # holes is the list of what the plan has to name and doesn't.
        #   [word for ...]            what goes into the new list
        #   for word in self.must     goes through the files or functions
        #   if not names(plan, word)  keeps a word the plan doesn't name
        holes = [word for word in self.must if not names(plan, word)]

        # We pick the answer: the fixed yes, "keep planning", or from plan 3 on "stop", so a person takes over.
        #   if not holes                nothing is missing: the fixed yes
        #   elif self.seen < MAX_PLANS  plan 1 or 2 with a hole: no, and why
        #   ', '.join(holes)            the missing names, ", " between them
        #   else                        plan 3 or later with a hole: stop
        if not holes:
            answer = self.yes
        elif self.seen < MAX_PLANS:
            answer = f"No, keep planning. The plan says nothing about {', '.join(holes)}."
        else:
            answer = "No. Stop here and end your turn. We have to talk about it."

        # The run shows how many of them the plan names: "[5] plan 1 names 5 of 6 files".
        #   self.say(...)                shows the line (print by default)
        #   len(self.must) - len(holes)  all of them minus the missing ones
        #   {self.what}                  the word for them: "files"
        self.say(f"[5] plan {self.seen} names {len(self.must) - len(holes)} of {len(self.must)} {self.what}")

        # If the plan has no hole, we also show its first "Way" line: the way it advises.
        #   re.search(...)       looks for the pattern in the plan; gives
        #                        None when it isn't there
        #   r"^\W*(Way \w\b.*)"  the pattern: signs such as "- ", then
        #                        "Way", one letter, the rest of the line
        #   re.M                 lets ^ fit at the start of every line
        #   way := ...           names what was found, inside the if
        #   way[1]               the part in the brackets: "Way A: ..."
        if not holes and (way := re.search(r"^\W*(Way \w\b.*)", plan, re.M)):
            self.say(f"      {way[1]}")

        # We show the answer, broken into lines of 58 characters at most.
        #   f"... answer: {answer}"     the text, after six spaces
        #   textwrap.fill(..., 58)      breaks it into lines, between words
        #   subsequent_indent=" " * 14  14 spaces start each further line
        #   break_long_words=False      a long path stays in one piece
        #   break_on_hyphens=False      gift-card.ts is not cut at its "-"
        self.say(textwrap.fill(f"      answer: {answer}", 58, subsequent_indent=" " * 14, break_long_words=False, break_on_hyphens=False))

        # We return whether the plan is approved, and the answer.
        #   self.start_now and not holes  True only when the work starts now
        #                                 and nothing is missing: then
        #                                 PlanSession.show() ends plan mode
        #   answer                        the model gets it, as the result
        #                                 of ExitPlanMode
        return self.start_now and not holes, answer


def changed(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))


#   Good practice: compare the files that really changed with the files the approved plan names, and review any change outside the plan as a surprise.

#   Bad practice: approving the plan and never comparing the edits with it: a change to a file the plan never named slips through unreviewed.

# check(): compares the files that really changed with the approved plan.
#   def check(...)          makes a function with this name
#   plan: str               input: the text of the approved plan
#   before: dict[str, str]  input: each file's path -> its text, before
#   after: dict[str, str]   input: the same files after the edits
#   -> list[str]            returns a list of texts, one line for each
#                           surprise and each loose end
def check(plan: str, before: dict[str, str], after: dict[str, str]) -> list[str]:
    # Step 6:

    # changed(before, after) gives every file whose text is different after the change, sorted.
    paths = changed(before, after)

    # A changed file that the plan doesn't name is a surprise.
    #   f"{path} changed, ..."    the line that goes into the new list
    #   for path in paths         goes through the changed files
    #   if not names(plan, path)  keeps a file that the plan doesn't name
    surprises = [f"{path} changed, and the plan doesn't name it" for path in paths if not names(plan, path)]

    # We return the surprises, and then the loose ends.
    #   surprises if paths else [...]  the surprises; if no file changed,
    #                                  the line "nothing has changed"
    #   + loose_ends(before, after)    adds what the change left behind
    #                                  in the other files (Step 1)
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
