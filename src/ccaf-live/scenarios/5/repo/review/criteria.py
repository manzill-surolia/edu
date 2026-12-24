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


def past_findings() -> list[dict]:
    # Step 1: Load past findings that people have already judged.
    #   Why: a noise rate without labels proves nothing.
    #   - "real" led to a fix; "noise" was dismissed.
    return json.loads((ROOT / "evals" / "past_findings.json").read_text(encoding="utf-8"))


def noise_by_category(findings: list[dict]) -> dict[str, float]:
    # Step 2: Measure the noise per category.
    #   Why: one overall number hides which part of the prompt is weak.
    labels = defaultdict(list)
    for f in findings:
        labels[f["category"]].append(f["label"])
    return {category: group.count("noise") / len(group) for category, group in labels.items()}


def switch_off(rates: dict[str, float]) -> list[str]:
    # Step 3: Switch the noisy categories off, for now.
    #   Why: noise makes people ignore the rest; this wins their trust back.
    #   - Only for now: it also hides the real findings there.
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

    # Step 5: Score both prompts on the same snippets against the labels.
    #   Why: count noise and missed real findings: fewer reports may hide bugs.
    #   - The skip list was written from these 12: it only shows a fit.
    #   - Trust the gain only on labelled findings it wasn't written from.
    #   - ask() runs without REVIEW.md, so the vague run gets no criteria.
    say(f"[5] both prompts on the same snippets ({SOURCE}):")
    for name, prompt in (("vague", vague), ("explicit", explicit)):
        reported = reported_ids(prompt, f"criteria/{name}", findings)
        noise = sorted(reported - real)
        print(f"      {name:8} {len(reported)} reported, {len(noise)} noise, {len(real - reported)} real missed")
        print(f"               noise: {', '.join(noise) or 'none'}")
    if not LIVE:
        print("\nThese replies were written for this page. Use --live\n"
              "for a real run, and labelled findings the prompt was\nnot written from for a fair one.")


if __name__ == "__main__":
    main()
