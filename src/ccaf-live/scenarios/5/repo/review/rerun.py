"""
Review the next push without repeating comments already posted.

The posted findings go along with the new code, and code checks repeats.
  - Then review/suggest_tests.py suggests tests the shop doesn't have.

Run:
  python -m review.rerun          saved replies, no key needed
  python -m review.rerun --live   two real `claude -p` runs
"""

from __future__ import annotations

import json

from review.headless import ask
from review.sources import SECOND_PUSH, SHOP, as_text, python_files
from runner.claude_cli import SOURCE, load_prompt, load_schema, note


def posted_findings() -> list[dict]:
    # Step 1: Include prior review findings in context when re-running reviews after new commits.
    #
    #   Each `claude -p` run starts with an empty memory. When the author pushes a fix, a fresh review knows nothing of the comments it posted last time, so it can post the same feedback on pull requests again, and developers soon learn to skip the bot. The comments already posted are the memory it lacks.
    #
    #   Good practice: Send the comments already posted along with every re-review, because each claude -p run starts with no memory of the last one.
    #   Bad practice: Expecting a new run to remember the last review: it can't, so every push gets the same comments again, and developers stop reading them.
    #
    #   So posted_findings() loads shop/posted_findings.json, the findings posted after the first push, to send along with the new code.
    # json.loads(...) reads each posted finding with its id, file, line, function (symbol), category and issue, as the pull request shows them.
    return json.loads((SHOP / "posted_findings.json").read_text(encoding="utf-8"))


def rerun_schema() -> dict:
    """The findings of review/headless.py, plus the status of each earlier finding."""
    schema, earlier = load_schema("findings"), load_schema("earlier")
    schema["properties"] |= earlier["properties"]
    schema["required"] = [*earlier["required"], *schema["required"]]
    return schema


def review_again(posted: list[dict]) -> tuple[dict[str, str], list[dict]]:
    """The status of each earlier finding by id, and what this run reports."""
    # Step 2: Instruct Claude to report only new or still-unaddressed issues to avoid duplicate comments.
    #
    #   In one flat list, "still broken" and "newly broken" look alike, so the reviewer can't tell what to leave out. Two questions keep them apart: is each earlier finding fixed or still open, and which problems are new, not in that list?
    #
    #   Good practice: On a re-review, have Claude give each earlier finding a status, fixed or open, by its id, apart from the list of new findings.
    #   Bad practice: Asking for one flat list of everything wrong: an old problem still open looks like a new one, so its comment is posted a second time.
    #
    #   So review_again(posted) sends the posted findings after prompts/rerun.md, with the code of the second push on stdin, and reads both answers from one reply: ask(prompt, schema, replay, stdin, cwd, review_rules).
    # json.dumps(posted) puts the posted findings after "Earlier findings:", the last words of prompts/rerun.md.
    prompt = f"{load_prompt('rerun')} {json.dumps(posted)}"
    # as_text(SECOND_PUSH, python_files(SECOND_PUSH), numbers=True) is the code after the author's next push, numbered by line.
    code = as_text(SECOND_PUSH, python_files(SECOND_PUSH), numbers=True)
    # rerun_schema() adds "earlier", a status for each id, to the findings of schemas/findings.json.
    reply = ask(prompt, rerun_schema(), "rerun/second_push", stdin=code, cwd=SECOND_PUSH,
                review_rules=True)["structured_output"]
    # Back come the status of each earlier finding by id, and the findings this run reports.
    return {e["id"]: e["status"] for e in reply["earlier"]}, reply["findings"]


def place(finding: dict) -> tuple:
    """What stays the same when lines move. Two problems of one kind in one function would look alike."""
    return finding["file"], finding["symbol"], finding["category"]


def is_repeat(finding: dict, posted: list[dict], status: dict[str, str]) -> bool:
    # Step 3: Avoid duplicate comments in code too: hold back a new finding that repeats one still open.
    #
    #   A prompt can ask Claude not to repeat itself, but it cannot guarantee it: the card number in the log may come back as a "new" finding on another line. Line numbers move with every push, so a repeat is matched on what stays put: the file, the function and the kind of problem.
    #
    #   Good practice: Drop repeat comments in code as well, matched on file, function and kind of problem, because a prompt can ask Claude not to repeat but can't guarantee it.
    #   Bad practice: Trusting the prompt alone, or matching repeats by line number: lines move with every push, so an old finding comes back as a "new" one.
    #
    #   So is_repeat(finding, posted, status) compares place(finding) with the places of the posted findings that are still open; main() posts only what is not a repeat.
    # Only findings not marked "fixed" count, so a bug that comes back after its fix is reported again. No answer counts as open.
    still_open = [f for f in posted if status.get(f["id"]) != "fixed"]
    # place(finding) is the file, the symbol and the category, which stay the same when lines move.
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
