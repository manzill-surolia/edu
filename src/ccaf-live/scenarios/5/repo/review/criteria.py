"""
S5.2 · Explicit criteria, with false positives measured
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - "Be conservative" or "only report what you are sure of" does not cut
    false positives. Naming what to report and what to skip does.
  - "Flag a comment only when it contradicts the code" is a criterion.
    "Check that comments are accurate" is not.
  - One noisy category makes developers ignore the accurate ones too.
    Switch it off for now, fix its prompt, then bring it back.

KEY IDEAS
  - Measure on findings that people have judged. Without labels, "fewer
    comments" could just as well mean fewer real bugs found.
  - Distractor: "tell Claude to report only high-confidence findings".
    Wrong: that doesn't say where your team draws the line.
  - Distractor: "leave every category on while the prompts are being
    fixed". Wrong: the noise costs trust in every category, the accurate
    ones too.
  - Distractor: "switch to a stronger model". Wrong: it doesn't know
    what your team wants to hear about either.

RUN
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
    # Step 1: Start from findings that people have already judged. "real" led to a fix, "noise" was dismissed.
    # A rate without labels proves nothing.
    return json.loads((ROOT / "evals" / "past_findings.json").read_text(encoding="utf-8"))


def noise_by_category(findings: list[dict]) -> dict[str, float]:
    # Step 2: Measure per category. One overall number would hide which part of the prompt is weak.
    labels = defaultdict(list)
    for f in findings:
        labels[f["category"]].append(f["label"])
    return {category: group.count("noise") / len(group) for category, group in labels.items()}


def switch_off(rates: dict[str, float]) -> list[str]:
    # Step 3: Switch the noisy categories off today, so people trust the rest again. It is temporary,
    # because it also hides the real findings in those categories.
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

    # Step 5: Run both prompts over the same snippets and compare with the labels. The new skip list was
    # written from these same 12, so this shows only that it fits them. Before you trust the gain, score it
    # on labelled findings it was not written from. (ask() runs in the project's root without REVIEW.md, the
    # pipeline's own report-and-skip list, so the vague run gets no criteria from another file.)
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
