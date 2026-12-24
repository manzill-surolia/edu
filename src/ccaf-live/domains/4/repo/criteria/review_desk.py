"""
D4.1 · The review desk: say what to report and what to leave out
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Explicit criteria raise precision: name the categories to report
    and the ones to skip, each with an example. "Be conservative" and
    "high confidence only" don't say where the line is.
  - A noisy category costs trust in the accurate ones too. Switch it off
    for now, write its criteria, then bring it back.
  - Say what makes something a finding. A weakness is open now; a text
    that warns of it is not a weakness.
  - Define each severity level by its impact, with code. The same line
    is high in a payment and low in a statistic.

KEY IDEAS
  - Count the missed problems next to the false positives. A review that
    says nothing has no false positives either.
  - Distractor: "post only findings with a high confidence". Wrong: the
    model is just as sure of a finding that nobody wants.
  - Distractor: "hide findings that contain words like avoid". Wrong: a
    real weakness can be described with the same words.
  - Distractor: "rate it three times and take the majority". Wrong: that
    evens out chance, it doesn't say what high means.
  - Distractor: "train a filter on dismissed findings". Wrong as a first
    step: it needs data and copies the unclear line.

RUN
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


def review(client, pr: str) -> list[dict]:
    """One pull request, reviewed by the rules. The names under "Report" are the only categories there are."""
    rules = for_claude()
    response = client.messages.create(**review_request(pr, rules, findings_schema(list(parts(rules)[REPORT]))))
    return read_findings(response)


def review_all(client, reviewer=review) -> tuple[dict[str, list[dict]], list[dict]]:
    """Review the whole queue on an empty desk. Returns what was posted, and what a person has to review instead."""
    store.reset()
    for pr in QUEUE:
        try:
            store.post(pr, reviewer(client, pr))
        except NotReviewed as why:
            store.hand_over(pr, f"not reviewed: {why}")
    return dict(store.COMMENTS), list(store.HANDOVERS)


def switch_off(reviews: dict[str, list[dict]]) -> list[str]:
    # Step 3: Switch off the categories in which most findings were dismissed, so that people read the others
    # again. It is for a short time only: the real problems in them are hidden too, until the rules for them are written.
    return [category for category, (posted, noise) in by_category(reviews).items() if posted >= MIN_JUDGED and noise * 2 > posted]


def compare(before: dict[str, list[dict]], after: dict[str, list[dict]]) -> list[tuple[str, Score, Score]]:
    """[(pull request, its score before, its score after)]"""
    # Step 7: Review the same pull requests with the rules, every category switched on again, and count the same
    # way. A pull request that one of the two didn't finish is left out of both.
    return [(pr, score({pr: before[pr]}), score({pr: after[pr]})) for pr in QUEUE if pr in before and pr in after]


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
