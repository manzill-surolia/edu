"""
Refine with examples, tests and questions, not with more words.

Four jobs, each first asked in words and then refined the better way.
  - Examples settle a format, cases test each version,
    bugs are sent one by one or together, Claude asks first.

Run:
  python -m refine.next_message          scripted replies, no key
  python -m refine.next_message --live   real Claude. It shows you each
                                         version, and asks before it
                                         runs the code
"""

from __future__ import annotations

import re
import sys
import textwrap
from collections.abc import Callable
from dataclasses import dataclass, field

from claude_code.files import in_git
from claude_code.tools import copy_of_the_shop
from planning.start_a_ticket import changed
from refine.cases import JOBS, Job, examples, examples_page
from refine.check import Result, check, failures, plain, right
from refine.interview import Talk, ask_first

MAX_REPAIRS = 3  # after that a person has to read the code, and the cases
WE_TEST = "Use only Python's standard library. I run the cases myself and send you what fails."


@dataclass
class Work:
    """One job in one conversation: a version after each message, and what the cases say about it."""
    job: Job
    talk: Talk
    approve: Callable[[str], None] | None = None  # --live: a person reads the code before it runs
    versions: list[list[Result]] = field(default_factory=list)
    answer: str = ""

    def send(self, message: str) -> list[Result]:
        return self.look(self.talk.say(message))

    def look(self, answer: str) -> list[Result]:
        """Runs every case on the file as it is now, whatever Claude says about it."""
        self.answer = answer
        self.versions.append(check(self.job, self.talk.files, self.approve))
        return self.versions[-1]

    @property
    def wrong(self) -> list[Result]:
        return [result for result in self.versions[-1] if not result.right]


#   Good practice: tell the model what the right result is, with an example, when its output is wrong, instead of describing what looks wrong.

#   Bad practice: correcting with more description, such as "some dates are still wrong": the model guesses again, and here a date is still wrong after three messages.

# We define only_words(): it refines a job with messages in words alone, one after another, and returns nothing (-> None).
def only_words(work: Work, messages: list[str]) -> None:
    # Step 1:

    # We go through the messages one by one; work.send(message) gets the model's next version, and Work.look(answer) runs every case on the file as it is now.
    for message in messages:
        work.send(message)


#   Good practice: give the model 2 or 3 exact input-to-output examples, each settling a different question, when the result must have one exact form.

#   Bad practice: describing the format in prose, such as "dates are ISO 8601": it doesn't say whether 04/03/2021 is March or April, so the model has to guess.

# We define with_examples(): it adds the examples page to a request, as text (-> str).
def with_examples(request: str) -> str:
    # Step 2:

    # We return one f-string: the request, WE_TEST, a line that the rule behind the examples holds for every record, and examples_page(), the page with its three examples.
    return f"{request} {WE_TEST}\n\nThe examples show the exact result. The rule behind them holds for every record.\n\n{examples_page()}"


def with_tests(request: str, job: Job) -> str:
    tests = "\n".join(f"assert {job.name}({case.given!r}) == {case.want!r}  # {case.shows}" for case in job.cases)
    return f"{request} {WE_TEST}\n\nThe tests are there already, and they decide what is right:\n\n{tests}"


def until_right(work: Work, say=print) -> None:
    """Sends the failing cases back until none is left. The cases end the loop, not a sentence like "it works now"."""
    for repairs in range(MAX_REPAIRS + 1):
        results = work.versions[-1]
        print(f"      version {len(work.versions)}: {right(results)} of {len(results)} cases are right")
        if not work.wrong:
            return
        if work.answer.startswith("[stopped") or repairs == MAX_REPAIRS:
            break
        message = failures(work.job, results)
        say("[4] these go back:\n" + textwrap.indent("\n".join(message.splitlines()[1:9]), "      "))
        work.send(message)
    print("      not finished: " + (work.answer if work.answer.startswith("[stopped") else "read the code and the cases yourself"))


#   Good practice: group the bugs whose fixes touch the same data before you report them, because fixing one of them can break another.

#   Bad practice: treating every bug as separate without checking: two fixes to the same field, made one at a time, can undo each other.

# We define belong_together(): it says which bugs go into one message, the independent ones first, as [(bugs, the fields they share)]; for a bug alone, these are the fields of its own rule.
def belong_together(rules: dict[str, str], names: list[str]) -> list[tuple[list[str], list[str]]]:
    # Step 5:

    # For each bug we keep the set of field names its rule mentions as whole words (re.search with \b); a rule that is None counts as an empty text.
    reads = {bug: {name for name in names if re.search(rf"\b{name}\b", rule or "")} for bug, rule in rules.items()}

    # A rule that names no field can't be placed in a group, so we raise an error instead of a guess (:= keeps those bugs in unclear).
    if unclear := [bug for bug, its in reads.items() if not its]:
        raise ValueError(f"the rule of {', '.join(unclear)} names no field, so nobody can tell what it touches")

    # We start with no groups: a list of lists of bugs.
    groups: list[list[str]] = []

    # We go through the bugs one by one; each joins every group that it shares a field with, and so these groups become one.
    for bug in reads:
        # near keeps the groups with a bug whose fields overlap with this bug's (& gives the fields two sets have in common).
        near = [group for group in groups if any(reads[bug] & reads[other] for other in group)]

        # We keep the other groups, and add one new group: all of near put together (sum(near, []) joins the lists) with this bug.
        groups = [group for group in groups if group not in near] + [[*sum(near, []), bug]]

    # We define shared(): it gives the fields that at least two bugs of a group read; for a group of one bug, the fields of its rule.
    def shared(group: list[str]) -> list[str]:
        # We keep each field that min(2, len(group)) or more of the group's rules mention (the brackets are a short for loop).
        return [name for name in names if sum(name in reads[bug] for bug in group) >= min(2, len(group))]

    # We return each group, smallest first (sorted by len), its bugs in their first order, with the fields they share.
    return [(sorted(group, key=list(reads).index), shared(group)) for group in sorted(groups, key=len)]


#   Good practice: send related bugs in one detailed message so the first fix fits them all, and independent bugs one at a time so each change is clear.

#   Bad practice: sending related bugs one per message, or every bug at once: the first fix may break the next, or you can't tell which change moved which result.

# We define one_message(): it builds one repair request, as text (-> str), for a group of bugs in the same file.
def one_message(path: str, bugs: list[str], shared: list[str], reports: dict[str, dict]) -> str:
    # Step 6:

    # For each bug in bugs, an f-string writes one line: what the customer saw ('seen') and the rule it breaks ('rule'); "\n".join puts the lines one under another.
    text = "\n".join(f"- {bug}: {reports[bug]['seen']} The rule: {reports[bug]['rule']}" for bug in bugs)

    # If there is more than one bug (len(bugs) > 1), we use join to list the fields they share and say why they go together; one bug gets an empty text ("").
    why = f"\nThey belong together: {', '.join(shared)} is in more than one of these rules. Repair them in one change." if len(bugs) > 1 else ""

    # We return the whole message as one f-string: the file to repair (path), the bug lines (text), the reason (why) and WE_TEST.
    return f"Repair this in {path}, and nothing else:\n{text}{why}\n{WE_TEST}"


def flipped(before: list[Result], after: list[Result]) -> list[str]:
    """The cases whose result is another one now."""
    return [now.case.shows for then, now in zip(before, after) if plain(then.got) != plain(now.got)]


def ask_the_reader() -> Callable[[str], None]:
    """--live: a model wrote this code a moment ago. A person reads it before it runs on this computer, once per version."""
    seen = set(copy_of_the_shop().values())  # the shop's own files have been read

    def approve(code: str) -> None:
        if code in seen:
            return
        print("\n" + textwrap.indent(code, "      | ") + "\n")
        if input("Read it. Run this code on your computer? [y/N] ").strip().lower() not in ("y", "yes"):
            sys.exit("Not run.")
        seen.add(code)

    return approve


def main() -> None:
    from backend import store
    from claude_env import LIVE, get_client
    from demo.four_requests import AFTER, BEFORE, SCRIPT, WHO
    from explain import explained

    say = explained({
        1: "These messages only describe. What can be read in two ways, or isn't said, becomes a guess.",
        2: "An example shows the result, so there is nothing to guess. Each one settles something else.",
        3: "The tests come first, and from the team. An expected result is a decision, written down.",
        4: "The failing case goes back: input, expected, got. The cases end the loop, not Claude's word.",
        5: "Do two rules read the same field? Then the repair of one depends on the other.",
        6: "One message per group. A bug that stands alone shows what its repair changed.",
        7: "Claude asks before it builds. That brings up what Kofi knows and never wrote down.",
    })
    client, approve = get_client(SCRIPT), ask_the_reader() if LIVE else None

    def start(name: str) -> Work:
        return Work(JOBS[name], Talk(in_git(), accept_edits=True, client=client), approve)

    def listed(names: list[str], most: int = 2) -> str:
        more = [f"and {len(names) - most} more"] if len(names) > most else []
        return "\n".join(f"      - {name}" for name in names[:most] + more)

    if not LIVE:  # the four requests as they went before. With --live they would only cost more
        print("BEFORE: words, and then more words\n")
        for name, (what, messages) in BEFORE.items():
            work = start(name)
            only_words(work, messages)
            counts = ", ".join(str(right(results)) for results in work.versions)
            say(f"[1] {what}\n      {len(messages)} message{'s' * (len(messages) > 1)}: {counts} of {len(work.job.cases)} cases are right")
            print(f"      wrong: {work.wrong[-1].case.shows}" if work.wrong else "      nothing is wrong")
        print()

    print(f"AFTER, with examples: {WHO['record']} shows what comes out")
    work, shown = start("record"), JOBS["record"].cases[0]
    say(f"[2] {len(examples())} examples go into the request. The first says that\n      {shown.shows}:")
    for name in shown.want:
        if name in shown.given and shown.given[name] != shown.want[name]:
            print(f"      {name}: {shown.given[name]} -> {shown.want[name]}")
    print(f"      {len(work.job.cases) - len(examples())} more stay here. Does Claude get the rule?")
    work.send(with_examples(AFTER["record"]))
    until_right(work, say)

    print(f"\nTests first: {WHO['slug']} writes them before any code")
    work = start("slug")
    say(f"[3] {len(work.job.cases)} tests go into the request, for example:")
    print(f"      {work.job.cases[-1].given} -> {work.job.cases[-1].want}")
    work.send(with_tests(AFTER["slug"], work.job))
    until_right(work, say)

    print(f"\nBugs: {WHO['refund']} has three reports about one function")
    work, reports = start("refund"), store.REFUND_BUGS
    work.look("")
    groups = belong_together({bug: report["rule"] for bug, report in reports.items()}, list(work.job.cases[0].given))
    for bugs, fields in groups:
        say(f"[5] {', '.join(bugs)}: {', '.join(fields)} -> {'one message' if len(bugs) > 1 else 'a message of its own'}")
    for bugs, fields in groups:
        before = work.versions[-1]
        now = work.send(one_message(work.job.path, bugs, fields, reports))
        say(f"[6] {', '.join(bugs)} sent: {right(before)} -> {right(now)} of {len(now)} right. Changed:")
        print(listed(flipped(before, now)))
    if work.wrong:
        until_right(work, say)

    print(f"\nQuestions first: {WHO['stock']} lets Claude ask")
    work = start("stock")
    work.talk.answer = store.known_about
    answer = ask_first(work.talk, f"{AFTER['stock']} {WE_TEST}", work.job.path)
    early = len(changed(copy_of_the_shop(), work.talk.at_first_question or work.talk.files))
    say(f"[7] {len(work.talk.asked)} questions. Files written before the answers: {early}")
    for question, said in work.talk.asked:
        print(textwrap.fill(f"Claude: {question}", 56, initial_indent=" " * 6, subsequent_indent=" " * 14))
        print(textwrap.fill(f"{WHO['stock']}: {said}", 56, initial_indent=" " * 8, subsequent_indent=" " * 14))
    work.look(answer)
    until_right(work, say)


if __name__ == "__main__":
    main()
