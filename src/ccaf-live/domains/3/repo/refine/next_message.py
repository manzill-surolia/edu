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

# Names for the types below, from the inside out.
# One version of the code: what each case says about it, a Result per case.
Version = list[Result]

# Every version of one job, in the order they came.
Versions = list[Version]

# One group: the bugs that go into one message, ["QB-261", "QB-263"].
Group = list[str]

# Several groups, in a list.
Groups = list[Group]

# One message's bugs and the fields they share: (["QB-261", "QB-263"], ["company_id"]).
InOneMessage = tuple[Group, list[str]]

# One of these for each message to send, in the order they are sent.
MessagePlan = list[InOneMessage]


@dataclass
class Work:
    """One job in one conversation: a version after each message, and what the cases say about it."""
    job: Job
    talk: Talk
    approve: Callable[[str], None] | None = None  # --live: a person reads the code before it runs
    versions: Versions = field(default_factory=list)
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

# only_words(): refines a job with messages in words alone.
#   def only_words(...)  makes a function with this name
#   work: Work           input: one job in one conversation
#   messages: list[str]  input: the messages, one after another
#   -> None              returns nothing: work keeps each version
def only_words(work: Work, messages: list[str]) -> None:
    # Step 1:

    # We go through the messages one by one; work.send(message) gets the model's next version, and Work.look(answer) runs every case on the file as it is now.
    for message in messages:
        work.send(message)


#   Good practice: give the model 2 or 3 exact input-to-output examples, each settling a different question, when the result must have one exact form.

#   Bad practice: describing the format in prose, such as "dates are ISO 8601": it doesn't say whether 04/03/2021 is March or April, so the model has to guess.

# with_examples(): adds the page with the three examples to a request.
#   def with_examples(...)  makes a function with this name
#   request: str            input: what to write, in words
#   -> str                  returns the message to send, as one text
def with_examples(request: str) -> str:
    # Step 2:

    # We return one text: the request first, then the page with the examples that show the result.
    #   f"..."                 a text; each { } is filled with a value
    #   {request}              what to write, in words
    #   {WE_TEST}              standard library only, and we run the cases
    #   \n\n                   two line breaks: an empty line between
    #   The examples show ...  says that their rule holds for every record
    #   {examples_page()}      the page with its three examples, as text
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

# belong_together(): says which bugs go into one message.
#   def belong_together(...)  makes a function with this name
#   rules: dict[str, str]     input: each bug -> its rule, as text
#   names: list[str]          input: the field names, ["customer_id", ...]
#   -> MessagePlan            returns pairs: (bugs, the fields they share),
#                             the bugs that stand alone first
def belong_together(rules: dict[str, str], names: list[str]) -> MessagePlan:
    # Step 5:

    # We start the dict reads empty: it will lead from each bug to the set of the fields that its rule names, {"QB-262": {"paid_on"}, ...}.
    reads = {}

    # We go through the rules one by one: rules.items() gives each pair, a bug and the text of its rule.
    for bug, rule in rules.items():
        # We start an empty set for this bug's fields: set() keeps each name once.
        fields = set()

        # We go through the field names one by one, in the order of names.
        for name in names:
            # If re.search() finds the name as a whole word in the rule, we add it to the bug's fields.
            #   rf"\b{name}\b"  the name as a whole word:
            #                   "net" is not found in "internet"
            #   rule or ""      an empty text when the rule is None
            if re.search(rf"\b{name}\b", rule or ""):
                fields.add(name)

        # We keep the set in reads, under the bug's name.
        reads[bug] = fields

    # We start the list unclear empty: it will hold the bugs whose rule names no field.
    unclear = []

    # We go through reads one pair at a time: a bug and the set of its fields.
    for bug, fields in reads.items():
        # If the set is empty (not fields), the rule names no field, so we add the bug to unclear.
        if not fields:
            unclear.append(bug)

    # A rule that names no field can't be placed in a group, so we stop with an error (raise ValueError) instead of a guess.
    #   if unclear          true when the list has anything in it
    #   ', '.join(unclear)  the bugs as one text: "QB-261, QB-263"
    if unclear:
        raise ValueError(f"the rule of {', '.join(unclear)} names no field, so nobody can tell what it touches")

    # We start with no groups: [] is an empty list, and Groups says that it will hold lists of bugs.
    groups: Groups = []

    # We go through the bugs one by one; each joins every group that it shares a field with, and so these groups become one.
    for bug in reads:
        # We start the list near empty: the groups that have a bug whose fields overlap with this bug's.
        near = []

        # We go through the groups we have so far, one by one.
        for group in groups:
            # We go through the other bugs of the group, one by one.
            for other in group:
                # If & finds a field that both rules name (the set isn't empty), the group shares a field with this bug.
                #   reads[bug] & reads[other]  the fields both rules name
                if reads[bug] & reads[other]:
                    # We add the group to near.
                    near.append(group)

                    # One shared field is enough, so we stop looking in this group: break leaves the loop over its bugs.
                    break

        # We start the list apart empty: the groups that share no field with this bug.
        apart = []

        # We go through the groups again; a group that is not in near goes into apart, in the same order.
        for group in groups:
            # If the group is not one of the near groups, we add it to apart.
            if group not in near:
                apart.append(group)

        # The mistake would be to keep the near groups apart: their fixes touch the same fields, so we put their bugs into one list.
        #   sum(near, [])  starts from [] and adds each near group to it
        merged = sum(near, [])

        # The new group: the bugs of the near groups, then this bug.
        #   [*merged, bug]  a new list: merged's bugs one by one, then bug
        new_group = [*merged, bug]

        # The groups apart stay, and the new group comes behind them: [new_group] is a list with one group in it, and + joins the two lists into one.
        groups = apart + [new_group]

    # shared(): the fields that two or more bugs of a group read.
    #   def shared(...)  a function inside the function: it can read
    #                    reads and names
    #   group: Group     input: the bugs of one group
    #   -> list[str]     returns the field names; for a bug alone,
    #                    the fields of its own rule
    def shared(group: Group) -> list[str]:
        # We start the list common empty: the field names that enough rules of the group mention.
        common = []

        # We go through the field names one by one, in the order of names.
        for name in names:
            # We start the list mentions empty: a True or False for each bug of the group.
            mentions = []

            # For each bug of the group, we add True when its rule names the field (name in reads[bug]), else False.
            for bug in group:
                mentions.append(name in reads[bug])

            # sum() counts the bugs whose rule names the field: each True counts as 1.
            count = sum(mentions)

            # How many bugs must name it: min() gives the smaller one, 2, or 1 for a bug alone.
            enough = min(2, len(group))

            # If enough rules of the group name the field, we add it to common.
            if count >= enough:
                common.append(name)

        # We return the field names in common, in the order of names.
        return common

    # We return a pair for each group, the smallest group first.
    #   [(..., ...) for ...]     a short for loop: a list of pairs
    #   sorted(group, key=...)   the group's bugs, put in order
    #   key=list(reads).index    by a bug's place in reads: QB-261 first
    #   shared(group)            the fields that the group's bugs share
    #   for group in ...         goes through the groups
    #   sorted(groups, key=len)  the groups, the shortest first
    return [(sorted(group, key=list(reads).index), shared(group)) for group in sorted(groups, key=len)]


#   Good practice: send related bugs in one detailed message so the first fix fits them all, and independent bugs one at a time so each change is clear.

#   Bad practice: sending related bugs one per message, or every bug at once: the first fix may break the next, or you can't tell which change moved which result.

# one_message(): builds one repair request for a group of bugs.
#   def one_message(...)      makes a function with this name
#   path: str                 input: the file to repair
#   bugs: list[str]           input: the bugs of this message, ["QB-262"]
#   shared: list[str]         input: the fields they share, ["paid_on"]
#   reports: dict[str, dict]  input: each bug -> its report, a dict
#   -> str                    returns the message, as one text
def one_message(path: str, bugs: list[str], shared: list[str], reports: dict[str, dict]) -> str:
    # Step 6:

    # One line of text for each bug, the lines one under another.
    #   for bug in bugs       goes through the bugs of this message
    #   f"- {bug}: ..."       the line made for each one: "- QB-262: ..."
    #   reports[bug]['seen']  what the customer saw, from the bug's report
    #   reports[bug]['rule']  the rule that it breaks
    #   "\n".join(...)        puts a line break between the lines
    text = "\n".join(f"- {bug}: {reports[bug]['seen']} The rule: {reports[bug]['rule']}" for bug in bugs)

    # If there are two or more bugs (len(bugs) > 1), we say why they go together: the model must fix them in one change, or one fix can undo another.
    #   f"\nThey belong ..."  a new line with the reason
    #   ', '.join(shared)     the fields as one text: "company_id"
    if len(bugs) > 1:
        why = f"\nThey belong together: {', '.join(shared)} is in more than one of these rules. Repair them in one change."
    else:
        # If not, the bug is alone, so we set why to "" and the message adds nothing.
        why = ""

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
