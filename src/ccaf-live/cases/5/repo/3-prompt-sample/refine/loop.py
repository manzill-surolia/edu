"""
C5.3 · Refine the prompt on 5 pull requests before a batch of 200
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Refine a prompt on a small sample first, then send the batch. More
    answers are right the first time, and fewer requests go out twice.
  - The Message Batches API costs half as much and may take up to 24
    hours. Use it for work that nobody is waiting for.
  - A batch request is one call. Nobody runs your tools in the middle of
    it, so everything Claude has to know goes into the request.
  - Refining goes in rounds: run the tests, look at what failed, change
    the prompt for exactly that, run them again.
  - Where words leave room, an example with input and result helps.

KEY IDEAS
  - A gap in the prompt is in every answer. Five requests show it as
    well as 200 do.
  - Distractor: "the batch is half price, so just send it and see".
    Wrong: 200 requests with the same gap are paid for again.
  - Distractor: "ask for more thorough, comprehensive tests". Wrong:
    Claude can't know your fixtures from an adjective. Name them.
  - Distractor: "try it on the five newest pull requests". Wrong: they
    are often of one kind. Take one of each.

RUN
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

        # Step 4: Look at the kinds of problems, not at the single tests. Each kind gets the section that
        # answers it, and the sections of one round go in together. If a kind comes back although it has its
        # section, the words were not clear enough: the next section holds examples.
        added = []
        for kind in by_kind(done.rounds[-1]):
            sections = RULES.get(kind, [])
            if new := next((name for name in sections if name not in done.sections), None):
                added.append(new)
                log(f"[{4 if new == sections[0] else 5}] {kind} -> add the section \"{new}\"")
            else:
                log(f"    {kind} -> no section is left for this")
        if not added:
            return done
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
