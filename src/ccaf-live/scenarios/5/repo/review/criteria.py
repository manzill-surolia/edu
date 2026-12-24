"""
Measure false positives per category, and fix them with explicit criteria.

Past findings that people judged score a vague and an explicit prompt.
  - The labels are in evals/past_findings.json.
  - The prompts are prompts/criteria_vague.md and prompts/criteria.md.

Run:
  python -m review.criteria          saved replies, no key needed
  python -m review.criteria --live   two real `claude -p` runs
"""

from __future__ import annotations

import json
from collections import defaultdict

from claude_env import LIVE
from explain import explained
from review.headless import ask
from runner.claude_cli import ROOT, SOURCE, load_prompt, load_schema

TOO_NOISY = 0.75


#   Good practice: Keep past review comments that people marked real or noise, so you can measure how often Claude's comments are wrong instead of guessing.

#   Bad practice: Judging a review prompt by how convincing its comments sound: without people's labels, a false alarm reads just like a real bug.

def past_findings() -> list[dict]:
    # Step 1:

    return json.loads((ROOT / "evals" / "past_findings.json").read_text(encoding="utf-8"))


#   Good practice: Count false positives per category of comment, so you know which part of the review prompt to fix.

#   Bad practice: Tracking one overall number: "7 of 12 were noise" hides that most of it comes from remarks about comments and style, not from bugs.

def noise_by_category(findings: list[dict]) -> dict[str, float]:
    # Step 2:

    labels = defaultdict(list)
    for f in findings:
        labels[f["category"]].append(f["label"])
    # A category's noise rate is its "noise" labels over all of its findings.
    return {category: group.count("noise") / len(group) for category, group in labels.items()}


#   Good practice: Switch off a review category that is mostly noise while you fix its prompt, and note which real findings that hides, so developers keep trusting the rest.

#   Bad practice: Leaving a category on when three of every four of its comments are wrong: developers learn to skip the bot, real bug comments included.

def switch_off(rates: dict[str, float]) -> list[str]:
    # Step 3:

    return [category for category, rate in rates.items() if rate >= TOO_NOISY]


def reported_ids(prompt: str, replay: str, findings: list[dict]) -> set[str]:
    """The ids that one run reports. Claude sees each snippet, but not its label."""
    snippets = "\n\n".join(f"[{f['id']}]\n{f['code']}" for f in findings)
    reply = ask(prompt + "\nReturn the ids you report.", load_schema("reported"), replay, stdin=snippets)
    return {item["id"] for item in reply["structured_output"]["reported"]} & {f["id"] for f in findings}


def main() -> None:
    say = explained({
        1: "People judged these past review findings: real ones led to a fix, noise was dismissed. So noise can be measured.",
        2: "Count per category. One overall number would hide which part of the prompt is weak.",
        3: "Noisy categories make people ignore the rest too. Switch them off, but only for now: real findings are hidden as well.",
        4: "Instead of \"be conservative\", the new prompt draws the line in words that a reviewer could check.",
        5: "The labels score both prompts. Look at missed findings too: fewer reports could just mean fewer bugs found.",
    })

    findings = past_findings()
    real = {f["id"] for f in findings if f["label"] == "real"}
    say(f"[1] {len(findings)} past findings: {len(real)} real, {len(findings) - len(real)} noise")

    rates = noise_by_category(findings)
    for category, rate in rates.items():
        say(f"[2]   {category:9} {rate:4.0%} noise")

    off = switch_off(rates)
    lost = [f["id"] for f in findings if f["category"] in off and f["label"] == "real"]
    say(f"[3] off for now: {', '.join(off)} (also hides {', '.join(lost) or 'nothing'})")

    vague, explicit = load_prompt("criteria_vague"), load_prompt("criteria")
    say(f"[4] new prompt: {explicit.count(chr(10) + '- ')} things to report, and what to skip")

    #   Good practice: Score a changed prompt on noise and on real bugs missed, using labelled cases it was not written from; fewer comments may just mean fewer bugs found.

    #   Bad practice: Calling the new prompt better because it reports less, or testing it only on the cases it was written from: that shows it fits them, not that it works.

    # Step 5:

    say(f"[5] both prompts on the same snippets ({SOURCE}):")
    for name, prompt in (("vague", vague), ("explicit", explicit)):
        # Claude sees each snippet with its id, never its label: the labels only judge what comes back.
        reported = reported_ids(prompt, f"criteria/{name}", findings)
        # Reported but labelled noise is a false positive; labelled real but not reported is a missed bug.
        noise = sorted(reported - real)
        print(f"      {name:8} {len(reported)} reported, {len(noise)} noise, {len(real - reported)} real missed")
        print(f"               noise: {', '.join(noise) or 'none'}")
    # Saved replies show what the code does with an answer, not how well Claude reviews: a fair score needs --live.
    if not LIVE:
        print("\nThese replies were written for this page. Use --live\n"
              "for a real run, and labelled findings the prompt was\nnot written from for a fair one.")


if __name__ == "__main__":
    main()
