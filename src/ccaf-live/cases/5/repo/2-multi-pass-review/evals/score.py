"""
C5.2 · Which request could see which bug, and which bugs were found

stock_tracking.diff is a pull request with 14 files, and labels.json lists the eight bugs that were put in it on purpose:
six inside one file, two between files. verdict() looks at the requests that were really sent, before it looks at the
answers. Whether a request holds both files of a bug is a fact about our code. It doesn't depend on Claude.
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


def verdict(bug: dict, requests: list[str], issues: list[dict]) -> str:
    # Step 7: First ask whether any request held every file that the bug needs. If none did, no prompt and no
    # model could have found it there. Only then does "found" or "missed" say something about the review.
    if not any(set(paths_in(text)) >= {at["file"] for at in bug["places"]} for text in requests):
        return "can't see"
    return "found" if any(is_about(issue, bug) for issue in issues) else "missed"
