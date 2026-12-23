"""
S5.3 · Few-shot examples and severity levels that stay put
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Define each severity level with a code example, so the same problem
    gets the same level every time.
  - When instructions alone give uneven results, add 2-4 examples aimed
    at the unclear cases. Each says why this answer and not the likely
    other one.
  - The examples also show the format you want: location, issue,
    severity, suggested fix.
  - Include an example of acceptable code. It shows Claude where to stay
    quiet.

KEY IDEAS
  - Claude carries the reason in an example over to code it hasn't seen.
    That is why each example has one.
  - Stable and right are two checks. A prompt can give the wrong level
    every time.
  - Distractor: "define critical as very serious". Wrong: more
    adjectives leave the line as vague as before.
  - Distractor: "add many examples of clear cases". Wrong: Claude gets
    those right already. The borderline cases are the ones that jump.
  - Distractor: "run it again until the level looks right". Wrong: that
    hides the spread, and the next pull request has it again.

RUN
  python -m review.severity          saved replies, no key needed
  python -m review.severity --live   four real `claude -p` runs
"""

from __future__ import annotations

import json

from claude_env import LIVE
from explain import explained
from review.headless import ask
from runner.claude_cli import REVIEW_RULES, ROOT, SOURCE, load_prompt, load_schema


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
    # Step 3: Rate the same new snippets twice without REVIEW.md and twice with it. One run can't show whether
    # the levels are stable, because a single answer always looks reasonable.
    return [rate(with_rules, f"severity/{name}_{n}", cases) for n in ("first", "second")]


def compare(runs: list[dict[str, str]], cases: list[dict]) -> tuple[int, int]:
    # Step 4: Two checks. Stable means both runs agree; right means they agree on the team's level.
    # A prompt can be perfectly stable and still wrong, so look at both.
    stable = sum(runs[0].get(c["id"]) == runs[1].get(c["id"]) for c in cases)
    right = sum(all(run.get(c["id"]) == c["level"] for run in runs) for c in cases)
    return stable, right


def main() -> None:
    say = explained({
        1: 'A severity like "high" is only a feeling. A line of real code per level gives Claude something to compare with.',
        2: "The examples show the unclear cases. Each gives the reason for its level, which Claude can apply to new code.",
        3: "New code is rated without REVIEW.md, then with it. Twice each time, because one run can't show if a level is stable.",
        4: "Two checks: do both runs agree, and is it the team's level? A prompt can be stable and still wrong every time.",
    })

    cases, rules = snippets(), REVIEW_RULES.read_text(encoding="utf-8")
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
