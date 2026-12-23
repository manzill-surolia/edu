"""
S5.5 · No repeated comments after a push, and tests that add something
Scenario 5 · Claude Code for Continuous Integration

WHAT THE EXAM TESTS
  - Each CI run starts with no memory. On a re-run, give Claude the earlier findings and ask only for new
    problems and for the ones still open.
  - For test generation, give it the existing test files, so it doesn't suggest scenarios you already have.
  - Put your testing standards and fixtures in CLAUDE.md. Claude Code loads it in CI too.
    (A run with --bare doesn't. There, pass the file with --append-system-prompt-file, as page S5.6 does.)

EXAM TRAP
  Matching repeats by line number. The next push moves the lines, so the same problem looks new. Match on
  where it lives (file and function) and what kind of problem it is.

RUN
  python 05_rerun_and_tests.py          saved replies, no key needed
  python 05_rerun_and_tests.py --live   two real `claude -p` runs
"""

from __future__ import annotations

import ast
import json

from claude_cli import HERE, LIVE, PR, SOURCE, ask, load_schema, note

PUSH2 = HERE / "push2"  # the same files after the author's second push
STATUS = {"type": "array", "items": {
    "type": "object",
    "properties": {"id": {"type": "string"}, "status": {"type": "string", "enum": ["fixed", "still_open"]}},
    "required": ["id", "status"], "additionalProperties": False}}
RERUN = load_schema("findings")
RERUN["properties"]["earlier"] = STATUS
RERUN["required"] = ["earlier", "findings"]


def sources(folder, numbers: bool = False) -> str:
    """All the code in one text, with line numbers when the answer has to point at a line."""
    parts = []
    for path in sorted((folder / "shop").glob("*.py")):
        lines = path.read_text(encoding="utf-8").splitlines()
        parts.append(f"=== shop/{path.name}\n" + "\n".join(f"{n}: {x}" if numbers else x for n, x in enumerate(lines, 1)))
    return "\n\n".join(parts)


def place(finding: dict) -> tuple:
    """What stays the same when lines move. Two problems of one kind in one function would look alike."""
    return finding["file"], finding["symbol"], finding["category"]


def rerun_review() -> None:
    # Step 1: Load what was posted on this pull request. A new `claude -p` run knows nothing about it, so
    # without this list every push gets the same comments again.
    posted = json.loads((HERE / "posted_findings.json").read_text(encoding="utf-8"))
    print(f"[1] posted after push 1: {', '.join(f['id'] for f in posted)}")

    # Step 2: Send the list with the new code and ask two separate questions: is each old finding fixed, and
    # what is new. Mixed into one list, "still broken" and "newly broken" can't be told apart.
    prompt = ("The code on stdin is the latest push. For each earlier finding, say if it is fixed or still_open. "
              f"In findings, report only problems that are not in this list. Earlier findings: {json.dumps(posted)}")
    reply = ask(prompt, RERUN, "s5_rerun", stdin=sources(PUSH2, numbers=True), cwd=PR)["structured_output"]
    status = {e["id"]: e["status"] for e in reply["earlier"]}
    still_open = [f for f in posted if status.get(f["id"]) != "fixed"]  # no answer counts as open
    print(f"[2] {SOURCE}: " + ", ".join(f"{f['id']} {status.get(f['id'], 'no answer')}" for f in posted))

    # Step 3: Check for repeats in code as well, because a prompt can't guarantee it. Compare with the open
    # findings only: a fixed bug that comes back should be reported again.
    open_places = {place(f) for f in still_open}
    for f in reply["findings"]:
        action = "repeat, not posted" if place(f) in open_places else "NEW, post it"
        print(f"[3] {f['file']}:{f['line']} {f['symbol']}, {f['category']}")
        note(f["issue"])
        note(f"-> {action}")


def generate_tests() -> None:
    # Step 4: Show the existing tests and the fixtures next to the code. The standards come from
    # pr/CLAUDE.md, which Claude Code loads because it runs in that folder.
    test_files = sorted((PR / "tests").glob("*.py"))
    existing = "\n\n".join(f"=== tests/{p.name}\n{p.read_text(encoding='utf-8')}" for p in test_files)
    prompt = ("Suggest tests for shop/cart.py. Follow the testing standards in CLAUDE.md. Suggest only behaviour "
              "that the existing tests don't check, and expect what the docstrings promise, not what the code does.")
    tests = ask(prompt, load_schema("tests"), "s5_tests", stdin=sources(PR) + "\n\n" + existing, cwd=PR)["structured_output"]["tests"]
    names = {n.name for n in ast.walk(ast.parse(existing_code(test_files))) if isinstance(n, ast.FunctionDef)}
    old = [name for name in names if name.startswith("test_")]
    print(f"[4] {len(old)} existing tests sent, {len(tests)} suggested ({SOURCE})")

    for t in tests:
        # Step 5: Cheap checks before a person reads them: valid Python, a new name, and an assertion. A test
        # that asserts nothing always passes. Then run them: one that fails may have found a real bug.
        problem = why_reject(t, names)
        print(f"[5] {t['name']}")
        note(t["covers"])
        note(f"-> {problem or 'keep'}")
    if not LIVE:
        note("With pytest, both kept tests fail on pr/, where they catch real bugs, and pass on push2/. README.md shows how.")


def existing_code(paths: list) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in paths)


def why_reject(test: dict, names: set[str]) -> str | None:
    try:
        nodes = list(ast.walk(ast.parse(test["code"])))
    except SyntaxError:
        return "reject: not valid Python"
    if names & {n.name for n in nodes if isinstance(n, ast.FunctionDef)}:
        return "reject: a test with this name exists"
    raises = any(isinstance(n, ast.Attribute) and n.attr == "raises" for n in nodes)
    if not raises and not any(isinstance(n, ast.Assert) for n in nodes):
        return "reject: it checks nothing"
    return None


if __name__ == "__main__":
    rerun_review()
    generate_tests()
