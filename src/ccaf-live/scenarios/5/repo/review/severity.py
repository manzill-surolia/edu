"""
Check that severity levels stay put, with and without few-shot examples.

New snippets are rated twice without REVIEW.md, and twice with it.
  - REVIEW.md holds one line of code per level, and examples.
  - The team's expected levels are in evals/severity_snippets.json.

Run:
  python -m review.severity          saved replies, no key needed
  python -m review.severity --live   four real `claude -p` runs
"""

from __future__ import annotations

import json

from claude_env import LIVE
from explain import explained
from review.headless import ask
from runner.claude_cli import ROOT, SOURCE, load_prompt, load_rules, load_schema

# One run's level for each snippet, by the snippet's id: {"A": "medium", "B": "high"}.
Ratings = dict[str, str]

# The ratings of several runs of the same snippets, one Ratings per run.
RatingRuns = list[Ratings]


def snippets() -> list[dict]:
    """New code, not the examples in REVIEW.md: testing on those would only show that Claude can copy.
    The expected levels are the team's own decision."""
    return json.loads((ROOT / "evals" / "severity_snippets.json").read_text(encoding="utf-8"))


def rate(with_rules: bool, replay: str, cases: list[dict]) -> dict[str, str]:
    """One run's level per snippet. The pipeline's reviews get the same REVIEW.md in the same way, so this
    tests the levels that decide about a merge."""
    schema = load_schema("ratings")
    schema["properties"]["ratings"]["items"]["properties"]["id"]["enum"] = [c["id"] for c in cases]
    code = "\n\n".join(f"[{c['id']}]\n{c['code']}" for c in cases)
    reply = ask(load_prompt("rate_snippets"), schema, replay, stdin=code, review_rules=with_rules)
    return {r["id"]: r["severity"] for r in reply["structured_output"]["ratings"]}


#   Good practice: Run the same prompt at least twice on the same new cases before you trust the model's ratings, and never test on the examples that are in the prompt.

#   Bad practice: Trusting one run, or testing on REVIEW.md's own examples: one answer has nothing to compare with, and the examples only show that the model can copy.

# rate_twice(): rates the same cases in two runs, with or without REVIEW.md, and returns each run's level per snippet.
#   def rate_twice(...)  makes a function with this name; main() runs it
#   with_rules: bool     input: True sends REVIEW.md along, False doesn't
#   name: str            input: names the saved replies: "examples"
#   cases: list[dict]    input: the new snippets, from snippets():
#                        {"id": "A", "code": "...", "level": "medium"}
#   -> RatingRuns        returns two Ratings, one for each run:
#                        [{"A": "medium", ...}, {"A": "medium", ...}]
def rate_twice(with_rules: bool, name: str, cases: list[dict]) -> RatingRuns:
    # Step 3:

    # We start an empty list for the ratings of the two runs.
    runs = []

    # We go through the two runs, "first" and "second", in that order.
    for n in ("first", "second"):
        # rate() rates the cases in one run; f"severity/{name}_{n}" names its saved reply, such as severity/examples_first, and we append its ratings to runs.
        runs.append(rate(with_rules, f"severity/{name}_{n}", cases))

    # We return the two runs' ratings.
    return runs


#   Good practice: Check that repeated runs agree with each other and with the answer your team chose, because a prompt can be stable and still wrong every time.

#   Bad practice: Counting agreement between runs alone: a snippet rated "low" in both runs looks fine, though the team decided it needs no comment at all.

# compare(): counts the snippets that both runs rated the same, and those where every run gave the team's level.
#   def compare(...)    makes a function with this name; main() runs it
#   runs: RatingRuns    input: the two runs' ratings, from rate_twice()
#   cases: list[dict]   input: the snippets, each with the team's "level"
#   -> tuple[int, int]  returns two counts: stable and right, (1, 1)
def compare(runs: RatingRuns, cases: list[dict]) -> tuple[int, int]:
    # Step 4:

    # stable starts at 0: no snippet counted yet.
    stable = 0

    # We go through the snippets one at a time.
    for c in cases:
        # If the first and the second run gave the same level, we count the snippet as stable (get() gives None for a missing one).
        if runs[0].get(c["id"]) == runs[1].get(c["id"]):
            stable += 1

    # right starts at 0: no snippet counted yet.
    right = 0

    # We go through the snippets again, one at a time.
    for c in cases:
        # We start by taking it that every run gave c["level"], the level the team chose in evals/severity_snippets.json.
        every_run_right = True

        # We go through the runs one at a time.
        for run in runs:
            # The mistake this catches: two runs that agree on the wrong level. So we check each run: did it give another level, or none?
            if run.get(c["id"]) != c["level"]:
                # If it did, the snippet is not right, so every_run_right becomes False.
                every_run_right = False

                # One wrong run is enough, so we stop looking: break leaves the loop over the runs.
                break

        # If every run gave the team's level, we count the snippet as right.
        if every_run_right:
            right += 1

    # We return both counts.
    return stable, right


def main() -> None:
    say = explained({
        1: 'A severity like "high" is only a feeling. A line of real code per level gives Claude something to compare with.',
        2: "The examples show the unclear cases. Each gives the reason for its level, which Claude can apply to new code.",
        3: "New code is rated without REVIEW.md, then with it. Twice each time, because one run can't show if a level is stable.",
        4: "Two checks: do both runs agree, and is it the team's level? A prompt can be stable and still wrong every time.",
    })

    cases, rules = snippets(), load_rules()
    say("[1] REVIEW.md: 3 levels, one line of code each")
    say(f"[2] {rules.count('<example>')} examples: medium, high, and one 'none'")

    for label, name, with_rules in (("task only", "task_only", False), ("with REVIEW.md", "examples", True)):
        runs = rate_twice(with_rules, name, cases)
        say(f"[3] {label}, 2 runs ({SOURCE}):")
        for c in cases:
            print(f"      {c['id']}: " + " / ".join(run.get(c["id"], "missing") for run in runs))
        stable, right = compare(runs, cases)
        total = len(cases)
        say(f"[4]   same level twice: {stable} of {total}, team's level twice: {right} of {total}")
    if not LIVE:
        print("\nThese replies were written for this page. Use --live\nto measure your own rules, with more than two runs.")


if __name__ == "__main__":
    main()
