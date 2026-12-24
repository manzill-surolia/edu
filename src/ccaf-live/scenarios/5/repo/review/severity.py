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

# We define rate_twice(): it rates the same cases in two runs, with or without REVIEW.md, and returns each run's level per snippet (-> list[dict[str, str]]).
def rate_twice(with_rules: bool, name: str, cases: list[dict]) -> list[dict[str, str]]:
    # Step 3:

    # We call rate() once for "first" and once for "second"; each names its saved reply, such as severity/examples_first (the brackets are a short for loop).
    return [rate(with_rules, f"severity/{name}_{n}", cases) for n in ("first", "second")]


#   Good practice: Check that repeated runs agree with each other and with the answer your team chose, because a prompt can be stable and still wrong every time.

#   Bad practice: Counting agreement between runs alone: a snippet rated "low" in both runs looks fine, though the team decided it needs no comment at all.

# We define compare(): it counts the snippets that both runs rated the same, and those where every run gave the team's level (-> tuple[int, int]).
def compare(runs: list[dict[str, str]], cases: list[dict]) -> tuple[int, int]:
    # Step 4:

    # stable counts the snippets where the first and the second run gave the same level (sum() counts each True as 1; get() gives None for a missing one).
    stable = sum(runs[0].get(c["id"]) == runs[1].get(c["id"]) for c in cases)

    # right counts the snippets where every run gave c["level"], the level the team chose in evals/severity_snippets.json.
    right = sum(all(run.get(c["id"]) == c["level"] for run in runs) for c in cases)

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
