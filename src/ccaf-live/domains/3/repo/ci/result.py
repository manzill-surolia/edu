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
    # Step 7: Ask first whether the run gave a result at all.
    #   Why: without it, a broken review looks like a clean one.
    #   - A run that stopped early has no findings either.
    #   - It ran out of turns or money, or the API didn't answer.
    try:
        run = json.loads(stdout)
    except ValueError:
        raise NoResult("claude printed no JSON") from None
    if not isinstance(run, dict) or run.get("is_error") or run.get("subtype") != "success":
        raise NoResult(why(run) if isinstance(run, dict) else "claude printed another kind of JSON")
    if not isinstance(run.get("structured_output"), dict):  # Claude wrote a text and no data; the exit code is 0 all the same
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
    # Step 2: Put each finding on its line, from its file and line fields.
    #   Why: "a problem near the end" can't become a comment; fields can.
    #   - File, line and severity are fields, so a script can place it.
    #   - A line the diff doesn't show goes into the text:
    #     GitHub would refuse the whole review for it.
    shown = {(path, number) for path, number, _ in diff_lines(diff) if number}
    on_line = [f for f in data["findings"] if (f["file"], f["line"]) in shown]
    elsewhere = [f"- {f['file']}:{f['line']} {comment_text(f)}" for f in data["findings"] if f not in on_line]
    still_open, fixed = by_status(data, comments)
    counts = f"New: {len(data['findings'])}. Still open: {len(still_open)}. Fixed: {len(fixed)}."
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
