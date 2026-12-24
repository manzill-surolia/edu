"""
What comes out of a run: the data, GitHub comments, and is the job green.

  python3 -m ci.result comments review.json pr.diff comments.json
      prints one review for GitHub, as JSON
  python3 -m ci.result gate review.json comments.json
      the exit code: 0 green, 1 a serious finding, 2 no result
  python3 -m ci.result tests tests.json <the test file>
      adds the new tests to the file

  - With --output-format json, claude prints an envelope:
    facts about the run, and Claude's data in `structured_output`.
  - The field `result` is text for people. No script reads it.
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

from ci.request import comments_in, diff_lines, earlier_findings, functions_of, level_of, read, tests_in

SERIOUS = ("critical", "high")  # with one of these, the pull request waits


class NoResult(Exception):
    """The run ended without data. Its text says why."""


def data_of(stdout: str) -> dict:
    """The data of a run that has finished its work."""
    # Step 7: When Claude Code itself stops a run, there is no result: ask first whether the run gave one at all.
    #
    #   A run can end without doing its work: it ran out of turns or money, the API didn't answer, or Claude wrote a text and no data. Then there are no findings either, and a gate that only counts findings turns green, so a broken review looks like a clean one.
    #
    #   Good practice: check that an automated Claude run finished with a result (subtype success, structured output present) before reading its findings.
    #   Bad practice: counting findings without checking how the run ended: a run stopped by its turn or budget limit has no findings, so a broken review looks clean.
    #
    #   So no script reads a result before this check, and a run without one turns the gate red: data_of(stdout) returns the structured_output of a finished run, or raises NoResult with the reason.
    # First, the output has to be JSON at all.
    try:
        run = json.loads(stdout)
    except ValueError:
        raise NoResult("claude printed no JSON") from None
    # is_error, or a subtype other than success (such as error_max_turns), means the run stopped early; why(run) says how.
    if not isinstance(run, dict) or run.get("is_error") or run.get("subtype") != "success":
        raise NoResult(why(run) if isinstance(run, dict) else "claude printed another kind of JSON")
    # Claude may write a text and no data, and the exit code is 0 all the same: that is no result either.
    if not isinstance(run.get("structured_output"), dict):
        raise NoResult("no structured_output")
    return run["structured_output"]


def why(run: dict) -> str:
    kind = run.get("subtype")
    return str(kind if kind != "success" else run.get("result") or "is_error").splitlines()[0]


def by_status(data: dict, comments: list[dict]) -> tuple[list[dict], list[dict]]:
    """The earlier findings: (still open, fixed). One that Claude says nothing about is still open."""
    said = {entry["id"]: entry["status"] for entry in data["earlier"]}
    earlier = earlier_findings(comments)
    return [e for e in earlier if said.get(e["id"]) != "fixed"], [e for e in earlier if said.get(e["id"]) == "fixed"]


def comment_text(finding: dict) -> str:
    return f"{finding['severity']}: {finding['finding']}\n\nFix: {finding['fix']}"


def github_review(data: dict, diff: str, comments: list[dict]) -> dict:
    """The body for POST /repos/{owner}/{repo}/pulls/{number}/reviews."""
    # Step 2: Post machine-parseable structured findings as inline PR comments: each one on its line, by its file and line fields.
    #
    #   A finding such as "a problem near the end of the handler" can't become a comment on a line. With --output-format json and --json-schema, every finding comes with the fields file, line and severity, so a script can place it, as "critical: Nobody checks who sent the message" on line 7 in the run. But GitHub refuses the whole review if one comment is on a line the diff doesn't show.
    #
    #   Good practice: ask Claude for findings as data with file and line fields (--json-schema), and let code decide which ones can be inline comments on the diff.
    #   Bad practice: posting each finding straight on its line: one line the diff doesn't show and GitHub refuses the whole review; findings in prose can't be placed at all.
    #
    #   So code, not Claude, decides where each finding goes: github_review(data, diff, comments) builds the body for GitHub's review API, a comment on its line for each finding the diff shows, and the others in the text.
    # diff_lines(diff) numbers every line of the diff; only a line with a number can take a comment.
    shown = {(path, number) for path, number, _ in diff_lines(diff) if number}
    # A finding whose file and line the diff shows goes on that line.
    on_line = [f for f in data["findings"] if (f["file"], f["line"]) in shown]
    # Any other finding goes into the review's text, so GitHub doesn't refuse the whole review for it.
    elsewhere = [f"- {f['file']}:{f['line']} {comment_text(f)}" for f in data["findings"] if f not in on_line]
    # by_status(data, comments) sorts the earlier findings into still open and fixed, by what Claude said of each id.
    still_open, fixed = by_status(data, comments)
    counts = f"New: {len(data['findings'])}. Still open: {len(still_open)}. Fixed: {len(fixed)}."
    # One review: the counts and the other findings in its body, and one inline comment per finding on its line.
    return {"event": "COMMENT", "body": "\n".join([counts, *elsewhere]),
            "comments": [{"path": f["file"], "line": f["line"], "side": "RIGHT", "body": comment_text(f)} for f in on_line]}


def gate(stdout: str, comments: list[dict]) -> int:
    """The exit code of the job's last step."""
    try:
        data = data_of(stdout)
    except NoResult:
        return 2
    levels = [f["severity"] for f in data["findings"]] + [level_of(e["comment"]) for e in by_status(data, comments)[0]]
    return 1 if any(level in SERIOUS for level in levels) else 0


def names_in(code: str) -> set[str]:
    """What a test file defines: its tests, also those in a class, its fixtures and helpers, its constants."""
    constants = {t.id for n in ast.parse(code).body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    return constants | functions_of(code) | {t["name"] for t in tests_in(code, set())}


def add_tests(test_code: str, tests: list[dict]) -> str:
    """The test file with the new tests at its end. Code with a name that is taken stays out: in Python the second function
    with a name replaces the first one. pytest would never run the old test again, or run it with another fixture."""
    for test in tests:
        try:
            names, is_test = names_in(test["code"]), tests_in(test["code"], set())
        except SyntaxError:
            raise NoResult(f"the new test {test['name']} is not valid Python") from None
        if is_test and not names & names_in(test_code):
            test_code = f"{test_code.rstrip()}\n\n\n{test['code'].strip()}\n"
    return test_code


def main(kind: str = "", stdout: str = "", first: str = "", second: str = "") -> None:
    try:
        if kind == "comments" and second:
            print(json.dumps(github_review(data_of(read(stdout)), read(first), comments_in(second))))
        elif kind == "gate" and first:
            sys.exit(gate(read(stdout), comments_in(first)))
        elif kind == "tests" and first:
            file = Path(first)
            file.write_text(add_tests(read(first) if file.is_file() else "", data_of(read(stdout))["tests"]), encoding="utf-8")
        else:
            sys.exit(__doc__)
    except NoResult as problem:
        print(f"There is no result: {problem}. Run the job again.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main(*sys.argv[1:5])
