"""
S5.5 · No repeated comments after a push, and tests that add something
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - Each CI run starts with no memory. On a re-run, give Claude the
    earlier findings and ask only for new problems and for the ones
    still open.
  - For test generation, give it the existing test files, so it doesn't
    suggest scenarios you already have.
  - Put your testing standards and fixtures in CLAUDE.md. Claude Code
    loads it in CI too. (A run with --bare doesn't. There, pass its text
    with --append-system-prompt, as the workflow of page S5.6 does.)

KEY IDEAS
  - A prompt makes repeats rare. A check in code stops them: same file,
    same function, same kind of problem.
  - Distractor: "match repeats by line number". Wrong: the next push
    moves the lines, so the same problem looks new.
  - Distractor: "write 'don't repeat yourself' in the prompt". Wrong on
    its own: a new run can't know what an earlier one posted. Send it
    the list.
  - Distractor: "more coverage shows that the new tests are good".
    Wrong: a test that asserts nothing raises coverage and always
    passes.

RUN
  python -m review.rerun          saved replies, no key needed
  python -m review.rerun --live   two real `claude -p` runs
"""

from __future__ import annotations

import json

from review.headless import ask
from review.sources import SECOND_PUSH, SHOP, as_text, python_files
from runner.claude_cli import SOURCE, load_prompt, load_schema, note


def posted_findings() -> list[dict]:
    # Step 1: Load what was posted on this pull request. A new `claude -p` run knows nothing about it, so
    # without this list every push gets the same comments again.
    return json.loads((SHOP / "posted_findings.json").read_text(encoding="utf-8"))


def rerun_schema() -> dict:
    """The findings of page S5.1, plus the status of each earlier finding."""
    schema, earlier = load_schema("findings"), load_schema("earlier")
    schema["properties"] |= earlier["properties"]
    schema["required"] = [*earlier["required"], *schema["required"]]
    return schema


def review_again(posted: list[dict]) -> tuple[dict[str, str], list[dict]]:
    """The status of each earlier finding by id, and what this run reports."""
    # Step 2: Send the list with the new code and ask two separate questions: is each old finding fixed, and
    # what is new. Mixed into one list, "still broken" and "newly broken" can't be told apart.
    prompt = f"{load_prompt('rerun')} {json.dumps(posted)}"
    code = as_text(SECOND_PUSH, python_files(SECOND_PUSH), numbers=True)
    reply = ask(prompt, rerun_schema(), "rerun/second_push", stdin=code, cwd=SECOND_PUSH,
                review_rules=True)["structured_output"]
    return {e["id"]: e["status"] for e in reply["earlier"]}, reply["findings"]


def place(finding: dict) -> tuple:
    """What stays the same when lines move. Two problems of one kind in one function would look alike."""
    return finding["file"], finding["symbol"], finding["category"]


def is_repeat(finding: dict, posted: list[dict], status: dict[str, str]) -> bool:
    # Step 3: Check for repeats in code as well, because a prompt can't guarantee it. Compare with the open
    # findings only: a fixed bug that comes back should be reported again. No answer counts as open.
    still_open = [f for f in posted if status.get(f["id"]) != "fixed"]
    return place(finding) in {place(f) for f in still_open}


def main() -> None:
    from explain import explained
    from review.suggest_tests import show_suggestions

    say = explained({  # steps 4 and 5 are in review/suggest_tests.py, with their notes
        1: "A new run remembers nothing about the last one. Without this list, every push would get the same comments again.",
        2: "The list goes along with the new code. Claude answers two questions: is each old finding fixed, and what is new?",
        3: "A prompt can't rule out repeats, so code compares file, function and kind of problem. Line numbers move with a push.",
    })
    posted = posted_findings()
    say(f"[1] posted after push 1: {', '.join(f['id'] for f in posted)}")
    status, found = review_again(posted)
    say(f"[2] {SOURCE}: " + ", ".join(f"{f['id']} {status.get(f['id'], 'no answer')}" for f in posted))
    for f in found:
        say(f"[3] {f['file']}:{f['line']} {f['symbol']}, {f['category']}")
        note(f["issue"])
        note("-> repeat, not posted" if is_repeat(f, posted, status) else "-> NEW, post it")
    show_suggestions()


if __name__ == "__main__":
    main()
