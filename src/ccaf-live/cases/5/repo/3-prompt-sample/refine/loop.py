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


def refine(client, sample: list[Pull], log=quiet) -> Refined:
    """Rounds on the same sample, until enough of it passes or no section is left to add."""
    done = Refined(BEFORE)
    while True:
        log(f"[2] round {len(done.rounds) + 1}: {len(sample)} requests, "
            + (f"standards with {len(done.sections)} section{'s' * (len(done.sections) > 1)}" if done.sections else "the old standards"))
        done.rounds.append(try_sample(client, sample, done.text))
        show(done.rounds[-1], log)
        if enough(done.rounds[-1]):
            return done

        # Step 4: Iterate on the prompt based on sample results: add the section that answers each kind of problem.
        #
        #   In this scripted run, with the three vague lines, all five answers build their own data, repeat a test the project already has and miss the case the change is about: tests that don't match the project's fixture conventions and duplicate scenarios already covered by existing tests. The same problem in many answers is a gap in the prompt, not a bad test, so it is fixed in the standards.
        #
        #   Good practice: When the same mistake shows up in many of Claude's answers, fix the prompt, not each answer: add the section that answers that kind of problem.
        #   Bad practice: Fixing each generated test by hand leaves the gap in the prompt, so the 200-request batch repeats the same mistake in every answer.
        #
        #   So each kind of problem of this round gets the next section of .claude/CLAUDE.md that answers it, from RULES, all in one go, in refine(client, sample, log).
        added = []
        # by_kind(found) groups the round's problems by kind: own data, repeat, edge case, broken.
        for kind in by_kind(done.rounds[-1]):
            # RULES[kind] lists the sections that answer a kind, in order: first the words, then the examples.
            sections = RULES.get(kind, [])
            # The first section not used yet is added; a kind that comes back despite its words gets the next one.
            if new := next((name for name in sections if name not in done.sections), None):
                added.append(new)
                log(f"[{4 if new == sections[0] else 5}] {kind} -> add the section \"{new}\"")
            else:
                log(f"    {kind} -> no section is left for this")
        # No section is left for any problem: more rounds would only cost requests.
        if not added:
            return done
        # standards(sections) builds the new text from .claude/CLAUDE.md, with only the sections chosen so far.
        done.sections += added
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
