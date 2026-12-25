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

# One finding of a review: {"location": {...}, "category": ..., ...}.
Finding = dict
# The findings that one review posted on one pull request.
Findings = list[Finding]
# Each pull request's name -> the findings its review posted.
Reviews = dict[str, Findings]
# One label: what people decided about some lines of a pull request.
Label = dict
# The labels of one pull request.
Labels = list[Label]
# Each pull request's name -> its labels, as in evals/labels.json.
LabelBook = dict[str, Labels]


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


#   Good practice: Grade the model's reviews against what people decided on past pull requests, and count the missed bugs next to the false positives.

#   Bad practice: Counting only "fewer comments" as success can hide a review that now also misses real bugs.

# score(): compares the findings of each review with the labels and adds them all up in one Score.
#   def score(...)              makes a function with this name; main()
#                               below calls it
#   reviews: Reviews            input: {"102-order-list": [finding, ...]}
#   labels: LabelBook = LABELS  input: what people decided; when it is
#                               left out, evals/labels.json
#   -> Score                    returns the counts: posted, bugs, missed,
#                               false positives, findings with no label
def score(reviews: Reviews, labels: LabelBook = LABELS) -> Score:
    # Step 7:

    # We start with an empty Score(): nothing posted, no bugs found, none missed, no false positives.
    total = Score()

    # We go through every pull request: name is its name, issues the list of findings its review posted.
    for name, issues in reviews.items():
        # We keep the real bugs this review found in the set found (a set holds each bug once).
        found = set()

        # We go through the findings of this pull request one by one.
        for issue in issues:
            # judge() gives the label for this finding: the bug whose lines and category fit, else the accepted pattern on that line, else None.
            label = judge(issue, labels[name])

            # No label fits: a person has to look, so we append it to total.unlabelled, neither a bug nor a false positive.
            if label is None:
                total.unlabelled.append(issue)

            # A label with a bug: the review found a real one, so we add the bug to found.
            elif label["bug"]:
                found.add(label["bug"])

            # A label without a bug: a false positive, so we append it to total.false with the team's reason ("why") that the line is fine.
            else:
                total.false.append((issue, label["why"]))

        # We add the number of findings this review posted (len(issues)) to total.posted.
        total.posted += len(issues)

        # We add the bugs it found to total.bugs (`|=` merges one set into another).
        total.bugs |= found

        # We start an empty set for the bugs the labels of this pull request name.
        labelled_bugs = set()

        # We go through the labels of this pull request.
        for label in labels[name]:
            # If the label names a bug (an accepted pattern has None), we add the bug to labelled_bugs.
            if label["bug"]:
                labelled_bugs.add(label["bug"])

        # A labelled bug that no finding hit is a missed bug: labelled_bugs minus found goes into total.missed, so "fewer comments" can't hide it.
        total.missed |= labelled_bugs - found

    # We return the Score with every pull request added up.
    return total


def in_words(s: Score) -> str:
    extra = f", {len(s.unlabelled)} without a label: look at them" if s.unlabelled else ""
    return f"{s.posted} posted, {len(s.false)} of them no bug, {len(s.missed)} of {len(s.bugs | s.missed)} bugs missed{extra}"


def wrapped(text: str) -> str:
    return textwrap.fill(text, 60, initial_indent="    ", subsequent_indent="      ", break_on_hyphens=False)


def place(issue: dict) -> str:
    return f"{issue['location']['file']}:{issue['location']['line']}"


# main(): runs the old prompt on the case study's pull request, then compares the old and the new set-up on every labelled pull request.
#   def main()  makes a function with this name; python -m evals.compare
#               runs it
#   -> None     returns nothing: it prints the comparison
def main() -> None:
    # We import LIVE from claude_env: True when the run was started with --live.
    from claude_env import LIVE

    # We import stand_in(), the scripted claude command that needs no key.
    from demo.stand_in import stand_in

    # We import explained(), which makes a print() that adds a step's note above its [n] line.
    from explain import explained

    # We import run_claude(), which starts the real claude command (--live).
    from review.command import run_claude

    # explained() gets one note for each step number and returns say(), a print() that writes the note above the first line starting with that [n].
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

    # With --live we run the real claude command (run_claude); the rest of the code is the same either way.
    if LIVE:
        run = run_claude
    else:
        # If not, we run the scripted one (stand_in), which needs no key.
        run = stand_in

    # build_command(OLD_PROMPT) gives the old set-up: the vague prompt and no standards.
    old = build_command(OLD_PROMPT)

    # We print a heading for the old set-up.
    print("BEFORE: the CI job sends the diff with this prompt:")

    # We print the old prompt in quotes, wrapped to 60 characters by wrapped().
    print(wrapped(f'"{OLD_PROMPT}"'))

    # We say which file the pull request adds.
    print("a new route in api/routes/users.js:")

    # diff_of() reads the diff of the case study's pull request.
    diff = diff_of(FIRST)

    # We keep lines 9 and 10 of it: splitlines() cuts the text into lines, and [8:10] takes those two.
    added_lines = diff.splitlines()[8:10]

    # We start an empty list for those lines without their + sign.
    code_lines = []

    # We go through the two lines.
    for line in added_lines:
        # We add the line without its first character, the + sign (line[1:]).
        code_lines.append(line[1:])

    # We print the lines one under the other ("\n".join puts a line break between them).
    print("\n".join(code_lines))

    # review() sends the diff of FIRST with the old command and gives the findings, or None when the run did not finish.
    first = review(run, old, FIRST)

    # A review that did not finish leaves nothing to compare, so we stop the program with SystemExit and a message.
    if first is None:
        raise SystemExit("Nothing to compare. Fix this first, then run it again.")

    # We print how many findings were posted; with none, len(first) is 0 and `or` prints 'nothing' instead.
    print(f"posted on the pull request: {len(first) or 'nothing'}")

    # For each finding we print its severity, its line and its explanation, wrapped by wrapped().
    for issue in first:
        print(wrapped(f"{issue['severity']} line {issue['location']['line']}: {issue['explanation']}"))

    # We take what the team decided about that line: the "why" of the first label of FIRST.
    #   LABELS[FIRST]  the labels of "101-create-user"
    #   [0]            the first of them
    #   ['why']        its reason: "the middleware, the model ..."
    team_reason = LABELS[FIRST][0]['why']

    # wrapped() wraps the sentence to 60 characters, and strip() takes off the indent in front.
    team_line = wrapped(f"The team: no bug here, {team_reason}.").strip()

    # We print it.
    print(team_line)

    # We print a heading for the new set-up.
    print("\nAFTER: say what to report and what to leave out")

    # history() reads the team's old review comments from evals/history.json.
    comments = history()

    # dismissed() counts the comments people dismissed, per pattern: {"express_middleware": 3, ...}.
    counts_per_pattern = dismissed(comments)

    # sum() adds up those counts: how many comments were dismissed in all.
    dismissed_count = sum(counts_per_pattern.values())

    # We say how many old comments there are and how many of them were dismissed.
    say(f"[1] {len(comments)} old comments, {dismissed_count} dismissed:")

    # For each pattern, most dismissed first, we print its count and its name (dismissed() counts them again).
    for pattern, count in dismissed(comments).items():
        print(f"    {count}  {pattern}")

    # for_claude() reads .claude/CLAUDE.md without the notes for people, with CONVENTIONS.md put in place of its @ line.
    standards = for_claude()

    # rules() cuts that text into its ## parts and the ### rules inside them: {part: {name: its text}}.
    parts = rules(standards)

    # We start an empty list for the names of the patterns to leave out.
    leave_out = []

    # We go through both LEAVE_OUT parts, "Depends on the place" and "Never report".
    for part in LEAVE_OUT:
        # We go through the names of the rules in this part.
        for name in parts[part]:
            # We add each name to leave_out.
            leave_out.append(name)

    # We say how many categories the "Always report" part (REPORT) defines.
    say(f"[2] .claude/CLAUDE.md: {len(parts[REPORT])} categories to report")

    # We print how many patterns are left out, and the first one's name.
    print(f"    and {len(leave_out)} patterns to leave out ({leave_out[0]} ...)")

    # We say how long the standards text is (`:,` writes the number with a comma, e.g. 5,123).
    say(f"[3] sent with CONVENTIONS.md: {len(standards):,} characters")

    # gaps() lists what the standards leave open: names without a rule, rules without code.
    open_points = gaps(standards)

    # We join them with "; ", or write 'none' when the list is empty (`or` gives the right side for an empty text).
    gaps_text = '; '.join(open_points) or 'none'

    # We say what is left open.
    say(f"[4] names without a rule, rules without code: {gaps_text}")

    # build_command(NEW_PROMPT, standards) gives the new set-up: the new prompt, with the standards passed in by --append-system-prompt.
    new = build_command(NEW_PROMPT, standards)

    # We show the shape of that command.
    say("[5] claude --bare -p <prompt>\n    --append-system-prompt <standards> --tools \"\" ...")

    # ci_differences() lists the arguments where the CI job's command in code-review.yml differs from new.
    differences = ci_differences(new)

    # We join them with ", ", or write 'nothing' when the two commands are the same.
    differences_text = ', '.join(differences) or 'nothing'

    # We print them: anything but 'nothing' means this comparison doesn't test what CI runs.
    print(f"    the CI job differs in: {differences_text}")

    # We say how many labelled pull requests there are (len(LABELS)).
    say(f"[6] {len(LABELS)} labelled pull requests, both set-ups:")

    # We print the table's two header lines (`:<18` fills 18 places, so the columns line up).
    print(f"    {'':<18}BEFORE        AFTER\n    {'':<18}bugs  no bug  bugs  no bug")

    # before is an empty dict: pull request name -> the findings of the old set-up.
    before = {}

    # after is the same for the new set-up.
    after = {}

    # We go through every labelled pull request by its name.
    for name in LABELS:
        # FIRST was reviewed with the old set-up already, so we reuse first.
        if name == FIRST:
            old_findings = first
        else:
            # Any other pull request: review() runs the old set-up on it.
            old_findings = review(run, old, name)

        # review() runs the new set-up on the same pull request.
        new_findings = review(run, new, name)

        # pair holds the two reviews, the old one first.
        pair = (old_findings, new_findings)

        # If either review did not finish (None), we skip this pull request with continue, so the two set-ups are still compared on the same pull requests.
        if None in pair:
            continue

        # We keep the old findings in before, under the pull request's name.
        before[name] = old_findings

        # And the new ones in after.
        after[name] = new_findings

        # We start an empty list for the two cells of this row.
        cells = []

        # We go through the two reviews, the old one first.
        for issues in pair:
            # score() counts the real bugs and the false positives of this one review.
            s = score({name: issues})

            # We add a cell: the two numbers, set right under the headers.
            #   {len(s.bugs):>4}   the bugs found, set right in 4 places
            #   {len(s.false):>6}  the false positives, set right in 6
            cells.append(f"{len(s.bugs):>4}  {len(s.false):>6}")

        # We print one row: the name, then the old and the new cells.
        print(f"    {name:<18}{'  '.join(cells)}")

    # We look again at two pull requests with the same User.create() call: FIRST in a route and JOB in a nightly job.
    for name, where in ((FIRST, "in a route"), (JOB, "in a job")):
        # If both its reviews finished (name in after), we print how many findings the new set-up posted there, or 'nothing'.
        if name in after:
            print(f"    AFTER, User.create() {where}: {len(after[name]) or 'nothing'} posted")

    # score() adds up the old reviews in before.
    before_score = score(before)

    # in_words() writes it as one sentence, and we say it.
    say(f"[7] BEFORE: {in_words(before_score)}")

    # The same for the new reviews in after.
    after_score = score(after)

    # We say that sentence too.
    say(f"[7] AFTER:  {in_words(after_score)}")

    #   Good practice: After each prompt change, read every false positive that is left, write or reword the rule it needs, and measure again.

    #   Bad practice: Calling the prompt finished after one good comparison: the false positives left, like a safe ORDER BY read as SQL injection, keep coming back.

    # Step 8:

    # We score the new reviews again and keep the Score in done.
    done = score(after)

    # We say how many false positives are still posted, or 'none'.
    say(f"[8] still posted, and no bug: {len(done.false) or 'none'}")

    # We go through each false positive left, with the team's reason (why) that it is no bug.
    for issue, why in done.false:
        # place() gives where it is, file:line: "api/routes/orders.js:8".
        location = place(issue)

        # We print that and what the review said, wrapped by wrapped().
        print(wrapped(f"{location} {issue['explanation']}"))

        # We print the team's reason and ask whether a rule covers it.
        print(wrapped(f"The team: {why}. Is there a rule for it?"))

    # Only with --live: a bug nobody saw, or a pattern nobody has labelled yet, so we print it for a person to decide and add a label.
    for issue in done.unlabelled:
        # place() gives where it is, file:line.
        location = place(issue)

        # We print that, what the review said, and the question for a person.
        print(wrapped(f"{location} {issue['explanation']} (no label: is it a bug?)"))

    # Scripted replies show what the code sends and counts, so without LIVE the run says so.
    if not LIVE:
        print("\nScripted replies (demo/stand_in.py): they show what the code\n"
              "sends and counts, not how well Claude reviews (--live).")


if __name__ == "__main__":
    main()
