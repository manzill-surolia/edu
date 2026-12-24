"""
What a run gets on stdin: the diff, earlier findings, the tests there are.

  python3 -m ci.request review pr.diff comments.json
      prints the request for /review-pr
  python3 -m ci.request tests <a file> <its test file>
      prints the request for /missing-tests

  - A job on GitHub is a new machine.
  - There, claude knows the repository's files and this text.
  - It knows nothing of the run before: what that run found
    or wrote has to be in here.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

BOT = "github-actions[bot]"  # who posts a comment with the job's own token
LEVELS = ("critical", "high", "medium")  # the first word of every comment that ci/result.py writes
HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")  # how many old lines, the first new line, how many new ones


def diff_lines(diff: str) -> list[tuple[str, int | None, str]]:
    """Every line of a diff as (file, its line in the new file, text). A removed line and a header have no number.
    Code counts here, because a model can miscount. GitHub takes a comment only on a line that has a number."""
    found, path, number, old, new = [], "", 0, 0, 0
    for text in diff.rstrip("\n").split("\n"):
        here = None
        if old > 0 or new > 0:  # inside a block: a removed SQL comment, "--- a note", is a line and no header
            if text.startswith("-"):
                old -= 1
            elif not text.startswith("\\"):  # "\ No newline at end of file"
                here, number, new, old = number, number + 1, new - 1, old - (not text.startswith("+"))
        elif block := HUNK.match(text):
            old, number, new = int(block[1] or 1), int(block[2]), int(block[3] or 1)
        elif text.startswith("+++ "):
            path = text[4:].rstrip("\t\r").removeprefix("b/")
        found.append((path, here, text))
    return found


def numbered(diff: str) -> str:
    return "\n".join(f"{number or '':>5} {text}" for _, number, text in diff_lines(diff))


def level_of(comment: str) -> str:
    """The severity in a comment of this pipeline. Empty for any other comment."""
    word = comment.partition(":")[0]
    return word if word in LEVELS else ""


def earlier_findings(comments: list[dict]) -> list[dict]:
    """What this pipeline has posted on the pull request, by GitHub's list of its comments. `line` is where the comment is
    now. GitHub moves it along with the code, and it is null when that line has changed."""
    return [{"id": c["id"], "file": c["path"], "line": c["line"], "comment": c["body"]} for c in comments
            if (c.get("user") or {}).get("login") == BOT and level_of(c["body"])]


def review_request(diff: str, comments: list[dict]) -> str:
    # Step 4: Include prior review findings in context when re-running reviews, each with its id, to avoid duplicate comments.
    #
    #   On the second push a new run knows nothing of the first. Given only the diff, it reports the old findings again, so a line of the pull request can get two comments for one problem.
    #
    #   Good practice: give a rerun review the earlier findings with their ids and ask which are fixed, because a new run remembers nothing of the last one.
    #   Bad practice: rerunning the review on the diff alone: it reports the old problems again, and the pull request gets two comments for one issue.
    #
    #   So the request carries every earlier finding of this pipeline with its id, and /review-pr tells Claude to say of each whether it is fixed and to report only new or still-unaddressed issues: review_request(diff, comments) writes the request.
    # earlier_findings(comments) keeps this pipeline's own comments: id, file, the line where GitHub shows it now, and the text.
    earlier = json.dumps(earlier_findings(comments), indent=1, ensure_ascii=False)
    # numbered(diff) puts each line's number in the new file in front of it, because code counts better than a model.
    return f"Findings from earlier pushes:\n{earlier}\n\nThe diff. The number in front is the line in the new file:\n\n{numbered(diff)}\n"


def functions_of(code: str) -> set[str]:
    return {n.name for n in ast.parse(code).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def tests_in(test_code: str, functions: set[str]) -> list[dict]:
    """Every test of a file: its name, its docstring, and what it does: what its mocks answer and how it calls the code."""
    found = []
    for node in ast.walk(ast.parse(test_code)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("test"):
            continue
        parts = list(ast.walk(node))
        # The list of cases: the second argument of a @pytest.mark.parametrize(...) decorator, written out by ast.unparse().
        does = []
        for d in node.decorator_list:
            if isinstance(d, ast.Call) and "parametrize" in ast.unparse(d.func):
                for a in d.args[1:2]:
                    does.append(ast.unparse(a))
        does += [ast.unparse(p) for p in parts if isinstance(p, ast.Assign) and isinstance(p.targets[0], ast.Attribute)]
        does += [ast.unparse(p) for p in parts if isinstance(p, ast.Call)
                 and (getattr(p.func, "id", None) or getattr(p.func, "attr", None)) in functions]
        found.append({"name": node.name, "says": (ast.get_docstring(node) or "").partition("\n")[0], "does": does})
    return found


def helpers_in(test_code: str) -> list[str]:
    """The fixtures and other functions of a test file, as a new test would write them."""
    return [f"{n.name}({ast.unparse(n.args)})" for n in ast.parse(test_code).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("test")]


def tests_request(path: str, test_path: str, files: dict[str, str]) -> str:
    code, test_code = files[path], files.get(test_path, "")
    # Step 5: Provide existing test files in context: what each test does and the fixtures, so new tests avoid duplicate scenarios.
    #
    #   Given only the paths of the code and its test file, Claude knows that tests exist, not which cases they cover: in the old pipeline, three of six new tests copy one that exists. Listing what each test does shows which cases are taken, and naming the fixtures means a new test uses them instead of building a second set.
    #
    #   Good practice: show Claude what each existing test covers and which fixtures exist before it writes tests, so it adds new cases and reuses the helpers.
    #   Bad practice: giving only the test file's path: Claude knows tests exist but not what they cover; in the old pipeline three of six new tests copied an existing one.
    #
    #   So the request lists each existing test with what it says and does, then the fixtures and helpers: tests_request(path, test_path, files) writes it.
    # tests_in(test_code, functions) reads each test: its name, the first line of its docstring, its cases, mocks and calls of the code.
    tests = [f"- {t['name']}: {'; '.join(filter(None, [t['says'], *t['does']]))}" for t in tests_in(test_code, functions_of(code))]
    # helpers_in(test_code) names the fixtures and helpers with their arguments, as a new test would call them.
    return "\n".join([f"The code: {path}", f"Its test file: {test_path}", "", "Tests that exist:", *(tests or ["none"]), "",
                      f"Fixtures and helpers: {', '.join(helpers_in(test_code)) or 'none'}"]) + "\n"


def read(path: str) -> str:
    """A diff can hold a file that isn't UTF-8. That must not stop the job."""
    return Path(path).read_bytes().decode("utf-8", errors="replace")


def comments_in(path: str) -> list[dict]:
    """`gh api --paginate --slurp` writes a list of pages, and each page is a list of comments."""
    return [comment for page in json.loads(read(path)) for comment in page]


def main(kind: str = "", first: str = "", second: str = "") -> None:
    if kind == "review" and second:
        print(review_request(read(first), comments_in(second)), end="")
    elif kind == "tests" and second:
        print(tests_request(first, second, {p: read(p) for p in (first, second) if Path(p).is_file()}), end="")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(*sys.argv[1:4])
