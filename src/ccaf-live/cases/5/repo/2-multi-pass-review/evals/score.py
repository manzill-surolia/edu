"""
Which request could see which bug, and which bugs were found.

stock_tracking.diff is a pull request with 14 files.
  - labels.json lists the eight bugs put in it on purpose:
    six inside one file, two between files.
verdict() looks at the requests really sent, before the answers.
  - Whether a request holds both files of a bug is a fact about our
    code. It doesn't depend on Claude.
"""

from __future__ import annotations

import json
from pathlib import Path

from review.diff import paths_in
from review.merge import places

HERE = Path(__file__).parent
DIFF = (HERE / "stock_tracking.diff").read_text(encoding="utf-8")
BUGS = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))


def name(bug: dict) -> str:
    return " + ".join(Path(at["file"]).stem for at in bug["places"])


def is_about(issue: dict, bug: dict) -> bool:
    """An issue with two places has to name the bug's two files. An issue with one has to point at a line of the bug."""
    files = {at["file"] for at in bug["places"]}
    if len(places(issue)) == 2:
        return len(files) == 2 and {path for path, _ in places(issue)} == files
    return any(issue["file"] == at["file"] and issue["line"] in at["lines"] for at in bug["places"])


#   Good practice: Before blaming the prompt for a missed bug, check that some request actually held every file the bug needs.

#   Bad practice: Counting a bug as "missed" by a pass that never got both files blames the model for context it was never given.

# We define verdict(): it says, as text (-> str), whether the requests could see a bug at all, and if so whether an issue found it.
def verdict(bug: dict, requests: list[str], issues: list[dict]) -> str:
    # Step 7:

    # paths_in() lists the files a request holds; if no request holds every file of the bug (`>=` asks "has all of"), we return "can't see".
    if not any(set(paths_in(text)) >= {at["file"] for at in bug["places"]} for text in requests):
        return "can't see"

    # is_about(issue, bug): an issue with two places names both files of the bug, one with one place points at a line of it; any() is True if one issue does, so "found", else "missed".
    return "found" if any(is_about(issue, bug) for issue in issues) else "missed"
