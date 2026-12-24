"""
Explicit review criteria: report this, leave that out.

A vague prompt makes the review post patterns the team accepts.
  - First the old prompt reviews the pull request of the case study.
  - Then the standards of .claude/CLAUDE.md go in, and both set-ups
    review the labelled pull requests, side by side.

Run:
  python -m evals.compare          scripted replies, no key needed
  python -m evals.compare --live   12 real `claude -p` runs
"""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

from review.command import NEW_PROMPT, OLD_PROMPT, build_command, ci_differences
from review.findings import findings, why_unfinished
from review.standards import LEAVE_OUT, REPORT, dismissed, for_claude, gaps, history, rules

HERE = Path(__file__).parent
LABELS = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))  # pull request: what people decided
FIRST = "101-create-user"  # the pull request of the case study: User.create() in a route
JOB = "103-import-users"  # the same call in a nightly job, where nothing catches its error


@dataclass
class Score:
    """One review, or several added up, compared with the labels."""
    posted: int = 0
    bugs: set[str] = field(default_factory=set)  # the real bugs it found
    missed: set[str] = field(default_factory=set)
    false: list[tuple[dict, str]] = field(default_factory=list)  # a finding, and why it is no bug
    unlabelled: list[dict] = field(default_factory=list)  # no label fits: a person has to look


def diff_of(name: str) -> str:
    return (HERE / "pull_requests" / f"{name}.diff").read_text(encoding="utf-8")


def review(run, command: list[str], name: str) -> list[dict] | None:
    """One pull request, reviewed. None when the review did not finish, and then it says why."""
    envelope = run(command, diff_of(name))
    if why := why_unfinished(envelope):
        print(f"    {name}: did not finish ({why[:200]})")
    return findings(envelope)


def judge(finding: dict, labels: list[dict]) -> dict | None:
    """The label for a finding: the bug, if line and category fit one, else the accepted pattern on that line."""
    at = finding["location"]
    here = [label for label in labels if label["file"] == at["file"] and at["line"] in label["lines"]]
    bug = next((label for label in here if label["bug"] and finding["category"] in label["categories"]), None)
    return bug or next((label for label in here if not label["bug"]), None)


#   Good practice: Grade Claude's reviews against what people decided on past pull requests, and count the missed bugs next to the false positives.

#   Bad practice: Counting only "fewer comments" as success can hide a review that now also misses real bugs.

def score(reviews: dict[str, list[dict]], labels: dict[str, list[dict]] = LABELS) -> Score:
    # Step 7:

    total = Score()
    for name, issues in reviews.items():
        found = set()
        for issue in issues:
            # judge(finding, labels) gives the bug whose lines and category fit, else the accepted pattern on that line, else None.
            label = judge(issue, labels[name])
            # No label fits: a person has to look, so it counts neither as a bug nor as a false positive.
            if label is None:
                total.unlabelled.append(issue)
            # A label with a bug: the review found a real one.
            elif label["bug"]:
                found.add(label["bug"])
            # A label without a bug: a false positive, kept with the team's reason why that line is fine.
            else:
                total.false.append((issue, label["why"]))
        total.posted += len(issues)
        total.bugs |= found
        # Every bug in the labels that no finding hit is a missed bug.
        total.missed |= {label["bug"] for label in labels[name] if label["bug"]} - found
    return total


def in_words(s: Score) -> str:
    extra = f", {len(s.unlabelled)} without a label: look at them" if s.unlabelled else ""
    return f"{s.posted} posted, {len(s.false)} of them no bug, {len(s.missed)} of {len(s.bugs | s.missed)} bugs missed{extra}"


def wrapped(text: str) -> str:
    return textwrap.fill(text, 60, initial_indent="    ", subsequent_indent="      ", break_on_hyphens=False)


def place(issue: dict) -> str:
    return f"{issue['location']['file']}:{issue['location']['line']}"


def main() -> None:
    from claude_env import LIVE
    from demo.stand_in import stand_in
    from explain import explained
    from review.command import run_claude

    say = explained({
        1: "Read old comments first. The reasons why people dismissed one say which rules are missing.",
        2: "Every rule has a name, a sentence and code, so \"is this one?\" has a yes or a no.",
        3: "The diff doesn't show how the team works. So the conventions go in with the standards.",
        4: "Code compares the names in the standards, the schema and the history. No Claude needed.",
        5: "The CI job must run the same command, or this comparison says nothing about it.",
        6: "Each one is reviewed twice, the old way and the new. An unfinished review doesn't count.",
        7: "The labels say what is a bug, not the review. Bugs that were missed count as well.",
        8: "What is still wrong shows which rule to write or reword next. Then run this again.",
    })
    run = run_claude if LIVE else stand_in
    old = build_command(OLD_PROMPT)

    print("BEFORE: the CI job sends the diff with this prompt:")
    print(wrapped(f'"{OLD_PROMPT}"'))
    print("a new route in api/routes/users.js:")
    print("\n".join(line[1:] for line in diff_of(FIRST).splitlines()[8:10]))
    first = review(run, old, FIRST)
    if first is None:
        raise SystemExit("Nothing to compare. Fix this first, then run it again.")
    print(f"posted on the pull request: {len(first) or 'nothing'}")
    for issue in first:
        print(wrapped(f"{issue['severity']} line {issue['location']['line']}: {issue['explanation']}"))
    print(wrapped(f"The team: no bug here, {LABELS[FIRST][0]['why']}.").strip())

    print("\nAFTER: say what to report and what to leave out")
    comments = history()
    say(f"[1] {len(comments)} old comments, {sum(dismissed(comments).values())} dismissed:")
    for pattern, count in dismissed(comments).items():
        print(f"    {count}  {pattern}")
    standards = for_claude()
    parts = rules(standards)
    leave_out = [name for part in LEAVE_OUT for name in parts[part]]
    say(f"[2] .claude/CLAUDE.md: {len(parts[REPORT])} categories to report")
    print(f"    and {len(leave_out)} patterns to leave out ({leave_out[0]} ...)")
    say(f"[3] sent with CONVENTIONS.md: {len(standards):,} characters")
    say(f"[4] names without a rule, rules without code: {'; '.join(gaps(standards)) or 'none'}")
    new = build_command(NEW_PROMPT, standards)
    say("[5] claude --bare -p <prompt>\n    --append-system-prompt <standards> --tools \"\" ...")
    print(f"    the CI job differs in: {', '.join(ci_differences(new)) or 'nothing'}")

    say(f"[6] {len(LABELS)} labelled pull requests, both set-ups:")
    print(f"    {'':<18}BEFORE        AFTER\n    {'':<18}bugs  no bug  bugs  no bug")
    before, after = {}, {}
    for name in LABELS:
        pair = (first if name == FIRST else review(run, old, name), review(run, new, name))
        if None in pair:
            continue  # left out of both, so the two set-ups are still compared on the same pull requests
        before[name], after[name] = pair
        cells = [f"{len(s.bugs):>4}  {len(s.false):>6}" for s in (score({name: issues}) for issues in pair)]
        print(f"    {name:<18}{'  '.join(cells)}")
    for name, where in ((FIRST, "in a route"), (JOB, "in a job")):
        if name in after:
            print(f"    AFTER, User.create() {where}: {len(after[name]) or 'nothing'} posted")
    say(f"[7] BEFORE: {in_words(score(before))}")
    say(f"[7] AFTER:  {in_words(score(after))}")

    #   Good practice: After each prompt change, read every false positive that is left, write or reword the rule it needs, and measure again.

    #   Bad practice: Calling the prompt finished after one good comparison: the false positives left, like a safe ORDER BY read as SQL injection, keep coming back.

    # Step 8:

    done = score(after)
    say(f"[8] still posted, and no bug: {len(done.false) or 'none'}")
    for issue, why in done.false:
        print(wrapped(f"{place(issue)} {issue['explanation']}"))
        print(wrapped(f"The team: {why}. Is there a rule for it?"))
    # Only with --live: a bug nobody saw, or a pattern nobody has labelled yet, so a person decides and adds a label.
    for issue in done.unlabelled:
        print(wrapped(f"{place(issue)} {issue['explanation']} (no label: is it a bug?)"))
    # Scripted replies show what the code sends and counts, so the run says so.
    if not LIVE:
        print("\nScripted replies (demo/stand_in.py): they show what the code\n"
              "sends and counts, not how well Claude reviews (--live).")


if __name__ == "__main__":
    main()
