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


#   Good practice: Send the comments already posted along with every re-review, because each claude -p run starts with no memory of the last one.

#   Bad practice: Expecting a new run to remember the last review: it can't, so every push gets the same comments again, and developers stop reading them.

# We define posted_findings(): it reads the findings already posted on the pull request after the first push, as a list of dicts (-> list[dict]).
def posted_findings() -> list[dict]:
    # Step 1:

    # We read shop/posted_findings.json as text, and json.loads() turns it into a list of dicts.
    return json.loads((SHOP / "posted_findings.json").read_text(encoding="utf-8"))


def rerun_schema() -> dict:
    """The findings of review/headless.py, plus the status of each earlier finding."""
    schema, earlier = load_schema("findings"), load_schema("earlier")
    schema["properties"] |= earlier["properties"]
    schema["required"] = [*earlier["required"], *schema["required"]]
    return schema


#   Good practice: On a re-review, have the model give each earlier finding a status, fixed or open, by its id, apart from the list of new findings.

#   Bad practice: Asking for one flat list of everything wrong: an old problem still open looks like a new one, so its comment is posted a second time.

# We define review_again(): it reviews the next push along with the posted findings, and returns the status of each earlier finding by id, and what this run reports.
def review_again(posted: list[dict]) -> tuple[dict[str, str], list[dict]]:
    # Step 2:

    # The prompt is prompts/rerun.md followed by the posted findings as JSON text (json.dumps).
    prompt = f"{load_prompt('rerun')} {json.dumps(posted)}"

    # as_text(SECOND_PUSH, python_files(SECOND_PUSH), numbers=True) is the code after the author's next push, numbered by line.
    code = as_text(SECOND_PUSH, python_files(SECOND_PUSH), numbers=True)

    # ask() runs the review in SECOND_PUSH with REVIEW.md; rerun_schema() adds "earlier", a status for each id, to the findings, and we keep the structured_output.
    reply = ask(prompt, rerun_schema(), "rerun/second_push", stdin=code, cwd=SECOND_PUSH,
                review_rules=True)["structured_output"]

    # Back come the status of each earlier finding by id (the braces are a short for loop that builds a dict), and the findings this run reports.
    return {e["id"]: e["status"] for e in reply["earlier"]}, reply["findings"]


def place(finding: dict) -> tuple:
    """What stays the same when lines move. Two problems of one kind in one function would look alike."""
    return finding["file"], finding["symbol"], finding["category"]


#   Good practice: Drop repeat comments in code as well, matched on file, function and kind of problem, because a prompt can ask the model not to repeat but can't guarantee it.

#   Bad practice: Trusting the prompt alone, or matching repeats by line number: lines move with every push, so an old finding comes back as a "new" one.

# We define is_repeat(): it says whether a new finding repeats a posted one that is still open (-> bool).
def is_repeat(finding: dict, posted: list[dict], status: dict[str, str]) -> bool:
    # Step 3:

    # We keep the posted findings whose status is not "fixed"; get() gives None for one with no status, so it counts as open (the brackets are a short for loop).
    still_open = [f for f in posted if status.get(f["id"]) != "fixed"]

    # place() is the file, the symbol and the category, which stay the same when lines move: a repeat has the place of a finding still open (the braces build a set).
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
