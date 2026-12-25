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


#   Good practice: Keep past review comments that people marked real or noise, so you can measure how often the model's comments are wrong instead of guessing.

#   Bad practice: Judging a review prompt by how convincing its comments sound: without people's labels, a false alarm reads just like a real bug.

# past_findings(): reads the past review findings that people labelled real or noise.
#   def past_findings()  makes a function with this name; main() runs it
#   -> list[dict]        returns the findings, one dict each: {"id": "F01",
#                        "category": "bug", ..., "label": "real"}
def past_findings() -> list[dict]:
    # Step 1:

    # We read evals/past_findings.json under ROOT as text, and json.loads() turns it into a list of dicts.
    #   ROOT / "evals" / ...  the path of evals/past_findings.json
    #   .read_text(...)       the file's text
    #   json.loads(...)       that text as Python: a list of 12 dicts
    return json.loads((ROOT / "evals" / "past_findings.json").read_text(encoding="utf-8"))


#   Good practice: Count false positives per category of comment, so you know which part of the review prompt to fix.

#   Bad practice: Tracking one overall number: "7 of 12 were noise" hides that most of it comes from remarks about comments and style, not from bugs.

# noise_by_category(): works out, for each category, the share of its findings that people labelled noise.
#   def noise_by_category(...)  makes a function with this name; main()
#                               runs it
#   findings: list[dict]        input: the 12 labelled findings, from
#                               past_findings()
#   -> dict[str, float]         returns each category's noise rate:
#                               {"bug": 0.33, ..., "style": 1.0}
def noise_by_category(findings: list[dict]) -> dict[str, float]:
    # Step 2:

    # labels is a defaultdict(list): a category not seen yet starts with an empty list.
    labels = defaultdict(list)

    # We go through every finding and append its label ("real" or "noise") to the list of its category.
    for f in findings:
        labels[f["category"]].append(f["label"])

    # A category's noise rate is the count of its "noise" labels over the number of its findings, len(group) (the braces are a short for loop that builds a dict).
    #   for category, group in ...  each category with its list of labels
    #   group.count("noise")        how many of them are "noise": 3
    #   / len(group)                over how many there are: 3 / 4 = 0.75
    #   {category: ...}             a dict: "comments" -> 0.75
    return {category: group.count("noise") / len(group) for category, group in labels.items()}


#   Good practice: Switch off a review category that is mostly noise while you fix its prompt, and note which real findings that hides, so developers keep trusting the rest.

#   Bad practice: Leaving a category on when three of every four of its comments are wrong: developers learn to skip the bot, real bug comments included.

# switch_off(): lists the categories to switch off for now: those whose noise rate is TOO_NOISY (0.75) or more.
#   def switch_off(...)      makes a function with this name; main() runs it
#   rates: dict[str, float]  input: each category's noise rate,
#                            {"bug": 0.33, ..., "style": 1.0}
#   -> list[str]             returns the categories to switch off:
#                            ["comments", "style"]
def switch_off(rates: dict[str, float]) -> list[str]:
    # Step 3:

    # We start an empty list for the categories to switch off.
    noisy = []

    # We go through rates, one category with its noise rate at a time, in their order.
    for category, rate in rates.items():
        # If three or more of every four of its findings are noise (rate >= TOO_NOISY, 0.75), developers learn to skip it, so we add the category to noisy.
        if rate >= TOO_NOISY:
            noisy.append(category)

    # We return the categories to switch off for now: ["comments", "style"].
    return noisy


def reported_ids(prompt: str, replay: str, findings: list[dict]) -> set[str]:
    """The ids that one run reports. Claude sees each snippet, but not its label."""
    snippets = "\n\n".join(f"[{f['id']}]\n{f['code']}" for f in findings)
    reply = ask(prompt + "\nReturn the ids you report.", load_schema("reported"), replay, stdin=snippets)
    return {item["id"] for item in reply["structured_output"]["reported"]} & {f["id"] for f in findings}


# main(): runs the five steps and prints each one: the labelled findings, the noise per category, what to switch off, the new prompt, and both prompts scored on the labels.
#   def main()  makes a function with this name; python -m review.criteria
#               runs it, with --live for two real `claude -p` runs
#   -> None     returns nothing: it prints
def main() -> None:
    # explained() gets one note for each step number and returns say(), a print() that writes the note above the first line starting with that [n].
    say = explained({
        1: "People judged these past review findings: real ones led to a fix, noise was dismissed. So noise can be measured.",
        2: "Count per category. One overall number would hide which part of the prompt is weak.",
        3: "Noisy categories make people ignore the rest too. Switch them off, but only for now: real findings are hidden as well.",
        4: "Instead of \"be conservative\", the new prompt draws the line in words that a reviewer could check.",
        5: "The labels score both prompts. Look at missed findings too: fewer reports could just mean fewer bugs found.",
    })

    # We load the labelled past findings with past_findings().
    findings = past_findings()

    # We start an empty set for the ids of the findings labelled "real".
    real = set()

    # We go through the findings one at a time, in their order.
    for f in findings:
        # If people labelled the finding "real", we add its id to real.
        if f["label"] == "real":
            real.add(f["id"])

    # We print how many findings there are, how many are real, and how many are noise (all of them minus the real ones).
    say(f"[1] {len(findings)} past findings: {len(real)} real, {len(findings) - len(real)} noise")

    # noise_by_category(findings) gives each category's noise rate.
    rates = noise_by_category(findings)

    # We print one line per category: its name padded to 9 characters ({category:9}) and its rate as a percent ({rate:4.0%}).
    for category, rate in rates.items():
        say(f"[2]   {category:9} {rate:4.0%} noise")

    # switch_off(rates) lists the categories too noisy to keep on.
    off = switch_off(rates)

    # We start an empty list for the real findings that switching those categories off hides as well.
    lost = []

    # We go through the findings one at a time, in their order.
    for f in findings:
        # If the finding is in a category switched off and people labelled it "real", switching off hides a real bug, so we add its id to lost.
        if f["category"] in off and f["label"] == "real":
            lost.append(f["id"])

    # We print the categories switched off for now and the real findings that hides, or "nothing" (`or` gives the second text when the first is empty).
    #   ', '.join(off)   the categories, one text: "comments, style"
    #   ', '.join(lost)  the real findings hidden: "F07"
    #   or 'nothing'     "nothing" when no real finding is hidden
    say(f"[3] off for now: {', '.join(off)} (also hides {', '.join(lost) or 'nothing'})")

    # load_prompt() reads the vague prompt, prompts/criteria_vague.md, without its notes for people.
    vague = load_prompt("criteria_vague")

    # load_prompt() reads the explicit prompt, prompts/criteria.md, the same way.
    explicit = load_prompt("criteria")

    # A line of a list in the prompt starts with a new line ("\n") and "- ".
    list_line = "\n- "

    # count() counts those lines in the new prompt: each is one kind of problem to report.
    things = explicit.count(list_line)

    # We print how many kinds of problem the new prompt asks for.
    say(f"[4] new prompt: {things} things to report, and what to skip")

    #   Good practice: Score a changed prompt on noise and on real bugs missed, using labelled cases it was not written from; fewer comments may just mean fewer bugs found.

    #   Bad practice: Calling the new prompt better because it reports less, or testing it only on the cases it was written from: that shows it fits them, not that it works.

    # Step 5:

    # We print the heading of step 5, with SOURCE: "claude -p" or "saved reply".
    say(f"[5] both prompts on the same snippets ({SOURCE}):")

    # We run the same snippets through both prompts, the vague one and the explicit one, each with its name.
    #   (("vague", vague), ...)  two pairs: a name and its prompt
    #   for name, prompt in ...  fills both names from each pair
    for name, prompt in (("vague", vague), ("explicit", explicit)):
        # The model sees each snippet with its id, never its label: reported_ids() returns the ids it reports, and the labels only judge what comes back.
        reported = reported_ids(prompt, f"criteria/{name}", findings)

        # Reported but labelled noise is a false positive, so we keep reported minus real, sorted().
        noise = sorted(reported - real)

        # We print how many were reported, how many were noise, and how many real ones were missed: labelled real but not reported (real - reported).
        print(f"      {name:8} {len(reported)} reported, {len(noise)} noise, {len(real - reported)} real missed")

        # We print the noise ids joined by ", ", or "none" (`or` gives the second text when the first is empty).
        print(f"               noise: {', '.join(noise) or 'none'}")

    # Saved replies show what the code does with an answer, not how well the model reviews, so without --live we say a fair score needs a real run.
    if not LIVE:
        print("\nThese replies were written for this page. Use --live\n"
              "for a real run, and labelled findings the prompt was\nnot written from for a fair one.")


if __name__ == "__main__":
    main()
