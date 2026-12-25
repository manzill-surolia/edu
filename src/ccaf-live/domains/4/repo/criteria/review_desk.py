"""
The review desk: say what to report and what to leave out.

Reviews the same pull requests before and after, against the team's
decisions on what is a problem.
  - Before: a vague prompt. A confidence cut-off doesn't fix it,
    and switching categories off hides real problems too.
  - After: the explicit rules in criteria/rules.md.

Run:
  python -m criteria.review_desk          scripted replies, no key needed
  python -m criteria.review_desk --live   real Claude: 12 short reviews
"""

from __future__ import annotations

import textwrap

from backend import store
from backend.changes import PULL_REQUESTS
from criteria.request import LEAVE_OUT, REPORT, NotReviewed, findings_schema, for_claude, parts, read_findings, review_request
from criteria.score import Score, by_category, decision_for, score

QUEUE = ["PR-61", "PR-62", "PR-63", "PR-64", "PR-65", "PR-66"]  # the team has decided on every line of these
MIN_JUDGED = 3  # one dismissed finding is no reason to switch a category off

# Names for the types below, from the inside out.
# One finding: what the model reports about one line of a change.
Finding = dict

# Several findings, in a list.
Findings = list[Finding]

# Each pull request -> its findings: {"PR-61": [finding, finding]}
Reviews = dict[str, Findings]

# A pull request that a person takes over: {"what": "PR-63", "reason": ...}
Handover = dict

# Several of those, in a list.
Handovers = list[Handover]

# One pull request scored twice: ("PR-61", Score before, Score after)
Comparison = tuple[str, Score, Score]


def review(client, pr: str) -> list[dict]:
    """One pull request, reviewed by the rules. The names under "Report" are the only categories there are."""
    rules = for_claude()
    response = client.messages.create(**review_request(pr, rules, findings_schema(list(parts(rules)[REPORT]))))
    return read_findings(response)


def review_all(client, reviewer=review) -> tuple[Reviews, Handovers]:
    """Review the whole queue on an empty desk. Returns what was posted, and what a person has to review instead."""
    store.reset()
    for pr in QUEUE:
        try:
            store.post(pr, reviewer(client, pr))
        except NotReviewed as why:
            store.hand_over(pr, f"not reviewed: {why}")
    return dict(store.COMMENTS), list(store.HANDOVERS)


#   Good practice: switch off a category whose comments are mostly dismissed while you write better rules for it, so people keep reading the comments that matter.

#   Bad practice: switching a noisy category off and forgetting it: its real problems stay hidden too, so turn it back on once its rules are written.

# switch_off(): names the categories to switch off for now.
#   def switch_off(...)  makes a function with this name
#   reviews: Reviews     input: each pull request -> its findings
#   -> list[str]         returns a list of names: ["style", "comments"]
def switch_off(reviews: Reviews) -> list[str]:
    # Step 3:

    # by_category() counts each category's comments: how many were posted, and how many were no problem.
    counts = by_category(reviews)

    # We start an empty list for the categories to switch off.
    noisy = []

    # We go through each category with its two counts.
    #   counts.items()             each category with its two counts
    #   category, (posted, noise)  fills three names: "comments", 3, 2
    for category, (posted, noise) in counts.items():
        # One dismissed finding is no reason to switch a category off: with fewer than MIN_JUDGED (3) comments, we go on to the next category (continue).
        if posted < MIN_JUDGED:
            continue

        # If over half of its comments were no problem (noise * 2 > posted, true for 2 of 3), we add the category to the list.
        if noise * 2 > posted:
            noisy.append(category)

    # We return the names of the categories to switch off: ["style", "comments"].
    return noisy


#   Good practice: test a prompt change on the same inputs, scored the same way, before and after, and leave out anything one of the runs didn't finish.

#   Bad practice: comparing runs on different pull requests, or with some categories still off: the numbers change for reasons other than the prompt.

# compare(): scores each pull request before and after, side by side.
#   def compare(...)     makes a function with this name
#   before: Reviews      input: the reviews made with the vague prompt
#   after: Reviews       input: the reviews made with the rules
#   -> list[Comparison]  returns a list: a pull request's name and its
#                        two scores, for each one that both runs finished
def compare(before: Reviews, after: Reviews) -> list[Comparison]:
    # Step 7:

    # We start an empty list for the comparisons.
    pairs = []

    # We go through the queue in its order: "PR-61" to "PR-66".
    for pr in QUEUE:
        # If one of the runs didn't finish this pull request, there is nothing to compare it with, so we skip it and go on to the next (continue).
        if pr not in before or pr not in after:
            continue

        # score() counts this pull request alone ({pr: ...} is a dict with one key), as the vague prompt reviewed it.
        score_before = score({pr: before[pr]})

        # score() counts the same pull request as the rules reviewed it.
        score_after = score({pr: after[pr]})

        # We append the three together, as a tuple: ("PR-61", Score before, Score after).
        pairs.append((pr, score_before, score_after))

    # We return the comparisons, in the queue's order.
    return pairs


def in_words(s: Score) -> str:
    return f"{s.posted} comments, {len(s.no_problem)} no problem; {len(s.missed)} of {s.problems} problems missed"


def listed(what: str, names) -> str:
    return textwrap.fill(f"{what}: {', '.join(names) or 'nothing'}", 56, initial_indent="    ", subsequent_indent="      ")


def main() -> None:
    from backend.changes import lines_of
    from backend.decisions import DECISIONS
    from claude_env import LIVE, get_client
    from criteria import old_desk
    from demo.review_day import SCRIPT
    from explain import explained

    say = explained({
        1: "The team has decided what is a problem, so false positives and misses can be counted.",
        2: "Confidence says how sure Claude is, not if the team wants to hear it.",
        3: "A category with mostly dismissed findings goes off for now. Its real problems are hidden too.",
        4: "Names and code say what to report and what to leave out. The schema uses the same names.",
        5: "A weakness is open now. Advice and defences use the same words, so the rules show both kinds.",
        6: "What is hit decides the level: money, a result or a chart. The code alone doesn't.",
        7: "All categories are on again. Missed problems count as much as false positives.",
    })
    client = get_client(SCRIPT)

    print(f"{len(QUEUE)} pull requests for the program that pays Oakrow's\nsuppliers. The team has decided what is a problem.\n")
    print("BEFORE, a prompt without rules:")
    print('    "The code should be well written and follow best\n     practices. Be conservative: report only what\n     matters."')
    before, unread = review_all(client, old_desk.review)
    if not before:
        raise SystemExit(f"No review was finished ({unread[0]['reason']}). Nothing to compare.")
    first = score(before)
    say(f"[1] {in_words(first)}")
    for category, (posted, noise) in by_category(before).items():
        print(f"      {category:<15} {noise} of {posted} no problem")
    print(listed("missed", first.missed))
    say("[2] post only what has a confidence of 0.8 or more?")
    print(f"    {in_words(score(old_desk.cut_off(before, 0.8)))}")
    off = switch_off(before)
    kept = score({pr: [f for f in findings if f["category"] not in off] for pr, findings in before.items()})
    say(f"[3] off for now: {', '.join(off) or 'nothing'}")
    print(f"    {in_words(kept)}")
    print(listed("hidden with them", [p for p in first.found if p not in kept.found]))
    print("What is wrong: nothing tells Claude where a problem\nstarts. A filter behind the prompt can't know it either.")

    print("\nAFTER, the rules in criteria/rules.md:")
    rules = parts(for_claude())
    say(listed("report", rules[REPORT]).replace("    ", "[4] ", 1))
    print(listed("leave out", rules[LEAVE_OUT]))
    after, unread_now = review_all(client)
    pairs = compare(before, after)
    both = [pr for pr, _, _ in pairs]

    if "PR-64" in both:
        say("[5] PR-64, docs/security.md, BEFORE -> AFTER:")
        texts = {number: code for _, number, _, code in lines_of("PR-64")}
        for d in sorted(DECISIONS["PR-64"], key=lambda d: d["lines"]):
            was, now = ("reported" if any(f["line"] in d["lines"] for f in r["PR-64"]) else "left out" for r in (before, after))
            print(f"    {textwrap.shorten(texts[d['lines'][0]][2:], 50, placeholder=' ...')}")
            print(f"      {'open now' if d['problem'] else d['why']}: {was} -> {now}")
    say("[6] an if without an else, in three files:")
    print(f"      {'':<17}{'the team':<10}{'BEFORE':<10}AFTER")
    for pr, line in (("PR-61", 12), ("PR-63", 12), ("PR-65", 7)):
        if pr in both:
            hit = decision_for(pr, {"file": lines_of(pr)[0][0], "line": line, "category": "error_handling"})
            old, new = (score({pr: r[pr]}).found.get(hit["problem"], ({"level": "missed"},))[0]["level"] for r in (before, after))
            print(f"      {hit['file'].split('/')[1]:<17}{hit['level']:<10}{old:<10}{new}")

    old, new = (score({pr: r[pr] for pr in both}) for r in (before, after))
    say(f"[7] {f'{len(both)} pull requests':<23}{'BEFORE':<10}AFTER")
    rows = [("comments", lambda s: s.posted), ("no problem", lambda s: len(s.no_problem)),
            ("problems missed", lambda s: f"{len(s.missed)} of {s.problems}"),
            ("level as the team's", lambda s: f"{s.right_level} of {len(s.found)}")]
    if old.undecided or new.undecided:  # only with --live: comments that no person has judged yet
        rows.insert(2, ("not decided yet", lambda s: len(s.undecided)))
    for name, count in rows:
        print(f"      {name:<21}{count(old):<10}{count(new)}")
    print(listed("no comment needed on", [f"{pr} {PULL_REQUESTS[pr]}" for pr, _, s in pairs if not s.posted]))
    for finding, why in new.no_problem:
        print(f"    the next rule to write: {finding['file'].split('/')[-1]}, line {finding['line']}\n      {finding['problem']}:\n      {why}")
    for finding in new.undecided:  # a new problem, a wrong line, or noise: a person has to say
        print(f"    not decided yet: {finding['file']}:{finding['line']} {finding['problem'][:80]}")
    for item in unread + unread_now:
        print(f"    in neither count: {item['what']}, {item['reason']}. A person takes it.")
    if not LIVE:
        print("\nScripted replies (demo/review_day.py): they show what the\ncode sends and counts, not how well Claude reviews.")


if __name__ == "__main__":
    main()
