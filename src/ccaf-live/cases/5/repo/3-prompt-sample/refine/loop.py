"""
Refine the prompt on 5 pull requests before a batch of 200.

A gap in the prompt is in every answer, so find it on a small sample.
  - Five pull requests get tests; code checks every test file.
  - Each kind of problem adds the section of the standards that answers
    it, until the sample passes. Then the batch is built.

Run:
  python -m refine.loop          scripted replies, no key needed
  python -m refine.loop --live   real Claude, 5 to 25 requests; builds
                                 the batch and doesn't send it
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from ci.batch import batch_requests, cost
from pull_requests.backlog import Pull
from refine.sample import NEEDED, by_kind, enough, good, pick, show, try_sample
from refine.standards import BEFORE, RULES, standards


def quiet(line: str) -> None:
    """The default log: say nothing."""


@dataclass
class Refined:
    text: str  # the standards of the last round
    sections: list[str] = field(default_factory=list)  # the sections of .claude/CLAUDE.md that are in it
    rounds: list[dict] = field(default_factory=list)  # what the checks found, round by round


# refine(): runs rounds on the same sample until enough of it passes, or until no section is left to add.
#   def refine(...)     makes a function with this name; main() runs it
#   client              the connection to the model, or scripted replies
#   sample: list[Pull]  input: the five pull requests, 1005 to 1197
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> Refined          returns the last standards, their sections and
#                       what the checks found in each round
def refine(client, sample: list[Pull], log=quiet) -> Refined:
    # done starts as a Refined with the team's old standards (BEFORE), no sections and no rounds.
    done = Refined(BEFORE)

    # while True repeats the rounds; only a return ends them.
    while True:
        # We write the start of the log line: the round's number and how many requests it sends: "[2] round 1: 5 requests, ".
        round_line = f"[2] round {len(done.rounds) + 1}: {len(sample)} requests, "

        # If sections were added, the line says how many the standards hold.
        if done.sections:
            # We write the number of sections; the s is added only for more than one.
            #   len(done.sections)  how many sections: 3
            #   {'s' * (... > 1)}   "s" for more than one; else ""
            standards_note = f"standards with {len(done.sections)} section{'s' * (len(done.sections) > 1)}"
        else:
            # If not, the line says that the old standards are sent.
            standards_note = "the old standards"

        # We log both parts as one line: "[2] round 2: 5 requests, standards with 3 sections".
        log(round_line + standards_note)

        # try_sample() asks for the tests of every pull request in the sample with done.text and checks them; we append what it found to done.rounds.
        done.rounds.append(try_sample(client, sample, done.text))

        # show() logs how many pull requests have good tests and which problem is in which, for the last round ([-1]).
        show(done.rounds[-1], log)

        # If enough() says the last round passed, we return done: the batch may be built.
        if enough(done.rounds[-1]):
            return done

        #   Good practice: When the same mistake shows up in many of the model's answers, fix the prompt, not each answer: add the section that answers that kind of problem.

        #   Bad practice: Fixing each generated test by hand leaves the gap in the prompt, so the 200-request batch repeats the same mistake in every answer.

        # Step 4:

        # added starts as an empty list of the sections this round adds.
        added = []

        # We go through the kinds of problem the last round found, from by_kind(): own data, repeat, edge case, broken.
        for kind in by_kind(done.rounds[-1]):
            # RULES.get(kind, []) lists the sections that answer a kind, in order: first the words, then the examples (none for broken).
            sections = RULES.get(kind, [])

            # new starts as None: no section found yet.
            new = None

            # We go through the kind's sections in order, to find the first one that is not used yet.
            for name in sections:
                # If the section is not in the standards yet, it is the one we want: a kind that comes back despite its words gets the next one.
                if name not in done.sections:
                    # We keep the section's name in new.
                    new = name

                    # We stop looking (break): the first unused section is enough.
                    break

            # If no section is left for this kind, there is nothing to add for it.
            if not new:
                # We log that no section is left for the kind.
                log(f"    {kind} -> no section is left for this")

                # We go on with the next kind (continue).
                continue

            # We append the section to added.
            added.append(new)

            # If the section is the kind's first, the log line is marked [4], the words.
            if new == sections[0]:
                step_mark = 4
            else:
                # If not, it is the one after it, the examples: [5].
                step_mark = 5

            # We log which section answers the kind: "[4] own data -> add the section "Fixtures"".
            log(f"[{step_mark}] {kind} -> add the section \"{new}\"")

        # No section is left for any problem: more rounds would only cost requests, so we return done.
        if not added:
            return done

        # We add (+=) this round's sections to the ones chosen so far.
        done.sections += added

        # standards(sections) builds the new text from .claude/CLAUDE.md, with only the sections chosen so far.
        done.text = standards(done.sections)


def main() -> None:
    from collections import Counter

    from claude_env import LIVE, get_client
    from demo.stand_in import stand_in
    from explain import explained
    from pull_requests.backlog import backlog

    say = explained({
        1: "One pull request of every area. The newest five are all of one kind and would hide the other gaps.",
        2: "The sample gets the request that the batch will send. Only then does a good result count for it.",
        3: "Code runs each test with the change and without it. A test that passes both times hasn't seen it.",
        4: "The same problem in many answers is a gap in the prompt. Each kind gets the section that answers it.",
        5: "The section is there, the problem too: words leave room. An example shows which values to take.",
        6: "The gate. The limit was fixed before the first round. Below it, no batch is built.",
        7: "One request for each pull request. Its custom_id finds the result again, in any order.",
        8: "A gap in the prompt is in every request. Compare: each round on five, or each round on all.",
    })
    pulls = backlog()
    sample = pick(pulls)
    newest = Counter(pull.area for pull in pulls[-len(sample):])
    say(f"[1] the {len(sample)} newest of {len(pulls)}: " + ", ".join(f"{n} x {area}" for area, n in newest.items()))
    print("    one of every area instead:")
    for pull in sample:
        print(f"      {pull.number} {pull.title}")

    print("\nBEFORE: standards of three lines")

    def log(line: str) -> None:
        if line.startswith("[2] round 2"):
            print("\nAFTER: a section for every problem")
        say(line)

    client = get_client([stand_in] * 100)
    if LIVE:
        os.environ.pop("ANTHROPIC_API_KEY", None)  # the client has it now; the tests that Claude writes must not
    done = refine(client, sample, log)
    last = done.rounds[-1]
    say(f"\n[6] {good(last)} of {len(last)} passed, {NEEDED:.0%} needed: {'the batch may go' if enough(last) else 'no batch'}")
    if not enough(last):
        raise SystemExit("Read the tests that failed, write a clearer section in .claude/CLAUDE.md, and run this again.")
    requests = batch_requests(pulls, done.text)
    say(f"[7] {len(requests)} requests, {requests[0]['custom_id']} to {requests[-1]['custom_id']}: built, not sent")
    say(f"[8] {cost(done.rounds, len(pulls))}")
    if not LIVE:
        print("\nScripted replies (demo/stand_in.py): they show what\nthe checks find, not how well Claude writes tests.")


if __name__ == "__main__":
    main()
