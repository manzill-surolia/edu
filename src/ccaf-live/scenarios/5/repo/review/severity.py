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


def rate_twice(with_rules: bool, name: str, cases: list[dict]) -> list[dict[str, str]]:
    # Step 3: Rate new snippets twice without the few-shot examples and twice with them.
    #
    #   One answer always looks fine, because there is nothing to hold it against. A level is stable only if a second run of the same prompt on the same code gives it again, so the same three new snippets are rated four times: twice with the task alone, twice with REVIEW.md and its examples added. They are new code, because testing on the examples themselves would only show that Claude can copy.
    #
    #   Good practice: Run the same prompt at least twice on the same new cases before you trust Claude's ratings, and never test on the examples that are in the prompt.
    #   Bad practice: Trusting one run, or testing on REVIEW.md's own examples: one answer has nothing to compare with, and the examples only show that Claude can copy.
    #
    #   So rate_twice(with_rules, name, cases) calls rate(with_rules, replay, cases) for a first and a second run; with with_rules set, ask() adds REVIEW.md to the system prompt.
    # Each call is a run of its own, with its own saved reply: severity/<name>_first, then severity/<name>_second.
    return [rate(with_rules, f"severity/{name}_{n}", cases) for n in ("first", "second")]


def compare(runs: list[dict[str, str]], cases: list[dict]) -> tuple[int, int]:
    # Step 4: Check that both runs agree, and agree on the team's level, to achieve consistent classification.
    #
    #   Agreeing is not enough: a prompt could call snippet C "low" in both runs and still be wrong both times, because the team decided that C, a default the ops runbook documents, needs no comment at all. So two counts are kept: the snippets that got the same level twice, and those that got the team's level twice.
    #
    #   Good practice: Check that repeated runs agree with each other and with the answer your team chose, because a prompt can be stable and still wrong every time.
    #   Bad practice: Counting agreement between runs alone: a snippet rated "low" in both runs looks fine, though the team decided it needs no comment at all.
    #
    #   So compare(runs, cases) returns the two counts, stable and right, and main() prints them for the runs without REVIEW.md and the runs with it.
    # stable counts the snippets that got the same level in runs[0] and in runs[1].
    stable = sum(runs[0].get(c["id"]) == runs[1].get(c["id"]) for c in cases)
    # right counts the snippets where every run gave c["level"], the level the team chose in evals/severity_snippets.json.
    right = sum(all(run.get(c["id"]) == c["level"] for run in runs) for c in cases)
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
