"""
C2.5 · From one block of prose to a comment on the right line
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - -p (or --print) runs Claude Code once, without a person, and
    exits. That is what a CI job needs.
  - --output-format json with --json-schema gives data in the shape
    of your schema. It is in the field structured_output.
  - CLAUDE.md gives the run in CI the project's context: standards,
    what to report, what each severity level means.
  - After a new push, pass the earlier findings into the prompt and ask
    only for new or still-open issues, so no comment comes twice.

KEY IDEAS
  - A schema fixes the shape, not the truth. The line can still be
    wrong or outside the diff, so code checks it before it posts.
  - Distractor: "the job hangs, so give it a longer timeout". Wrong:
    without -p Claude Code waits for a person. No time is enough.
  - Distractor: "find file and line in the prose with a pattern".
    Wrong: the next review words it differently, or gives no line.
  - Distractor: "no issues in the result, so the code is clean".
    Wrong when the run failed. First check that it finished.

RUN
  python -m ci.review_pr          scripted results, no key needed
  python -m ci.review_pr --live   runs the real `claude` command
"""

from __future__ import annotations

import json
import re
import textwrap

from ci.claude_cli import ROOT, SCHEMA_FILE, review_command, run
from ci.diff_lines import read_diff
from ci.github_api import PretendGitHub
from ci.post_comments import comment_text, issues_of, post, takes_comment
from ci.read_result import read_result, schema_errors
from claude_env import LIVE


def show(text: str, indent: int = 6) -> None:
    """Print a longer text, indented and wrapped for a narrow terminal."""
    for line in text.split("\n"):
        if line:
            print(textwrap.fill(line, 62, initial_indent=" " * indent, subsequent_indent=" " * indent, break_on_hyphens=False))


def levels() -> tuple[list[str], list[str]]:
    """The severity levels that .claude/CLAUDE.md explains, and the ones that the schema allows."""
    memory = (ROOT / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
    issue = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))["properties"]["files"]["items"]["properties"]["issues"]["items"]
    return re.findall(r"^- ([A-Z]+): ", memory, re.M), issue["properties"]["severity"]["enum"]


def places_in(prose: str) -> list[str]:
    """What a script can find in a text: file names with a line number, such as src/api/auth.js:10."""
    return re.findall(r"[\w./-]+\.\w+:\d+", prose)


def main() -> None:
    from demo import pull_request_87 as demo
    from explain import explained

    say = explained({
        1: "The schema fixes what an issue has: a line, and a level from a short list. So a script can use it.",
        2: "The schema lists the levels. CLAUDE.md says what each one means in this team.",
        3: "-p runs once and exits. The two output flags give JSON, checked against the schema.",
        4: "First ask if the run finished. A failed run is not a review without issues.",
        5: "GitHub takes an inline comment only on a line of the diff. The rest goes into the summary.",
        6: "One call per issue puts it on its line. One more posts the summary.",
        7: "The job runs after every push. An issue that has its comment gets no second one.",
    })
    numbered, shown = read_diff(demo.DIFF)
    github = PretendGitHub(demo.REPO, demo.NUMBER, demo.COMMIT, shown)
    print(f"pull request {demo.NUMBER}: {demo.TITLE}\n")

    if not LIVE:  # the problem first: the old job ran `claude -p` with nothing else and posted what it printed
        prose = demo.scripted("before.txt")
        github.comment(prose)
        print('BEFORE: claude -p "Review this pull request"')
        show(prose)
        print(f"GitHub: {len(github.on_pull_request)} comment on the pull request, {len(github.on_lines)} on a line of code")
        print(f"places a script can find in the text: {len(places_in(prose))}\n")
        github = PretendGitHub(demo.REPO, demo.NUMBER, demo.COMMIT, shown)

    print("AFTER: the same pull request, with a schema")
    bad = {"line": "about 10", "severity": "Blocker", "category": "security", "message": "SQL injection"}
    say("[1] two mistakes that the schema doesn't let through:")
    for error in schema_errors({"summary": "", "files": [{"path": "src/api/auth.js", "issues": [bad]}], "overall_status": "APPROVED"}):
        show(error.removeprefix("files/0/issues/0/"))

    explained_levels, allowed = levels()
    say(f"[2] .claude/CLAUDE.md explains {', '.join(explained_levels)}")
    print(f"    the same levels as in the schema: {'yes' if explained_levels == allowed else 'NO'}")

    cmd = review_command()
    say("[3] claude -p <prompt> --output-format json")
    print("      --json-schema <text of pr-review-schema.json>")
    print(f"      {' '.join(cmd[7:11])}\n      {' '.join(cmd[11:15])}\n      < the diff, with line numbers")

    review, reason = read_result(run(cmd, numbered, demo.scripted("review.json")))
    say("[4] this run: " + (f"finished, {len(issues_of(review))} issues" if review else f"NOT USED ({reason})"))
    for name, file in ({} if LIVE else demo.OTHER_RUNS).items():
        other, why = read_result(demo.scripted(file))
        print(f"    {name}: " + (f"finished, {len(issues_of(other))} issues" if other else f"NOT USED ({why})"))
    if review is None:
        raise SystemExit("There is no review, so nothing is posted. In CI the check turns red here.")

    issues = issues_of(review)
    outside = [issue for issue in issues if not takes_comment(issue, shown)]
    say(f"[5] {len(issues) - len(outside)} of {len(issues)} issues are on a line of the diff")
    for issue in outside:
        print(f"    {issue['path']}:{issue['line']} is not, so it goes into the summary")

    done = post(review, shown, github)
    say(f"[6] POST .../pulls/{demo.NUMBER}/comments, {len(done.on_line)} times")
    for i, issue in enumerate(done.on_line):
        print(f"    {issue['path']}, line {issue['line']}")
        show(comment_text(issue) if i == 0 else textwrap.shorten(comment_text(issue), 56, placeholder=" ..."))
    print(f"    POST .../issues/{demo.NUMBER}/comments, once")
    show(done.summary)

    again = post(review, shown, github)  # the next push repaired nothing, so the review finds the same issues
    say(f"[7] the next push, the same issues: {len(again.on_line)} new, {len(again.already)} there already")
    print(f"\nGitHub: {len(github.on_lines)} comments on lines of code, {len(github.on_pull_request)} summaries (one per push)")

if __name__ == "__main__":
    main()
