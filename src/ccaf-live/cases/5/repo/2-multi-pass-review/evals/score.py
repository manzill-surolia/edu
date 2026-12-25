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

# verdict(): says whether the requests could see a bug at all, and if they could, whether an issue found it.
#   def verdict(...)     makes a function with this name; main() in
#                        review/multi_pass.py runs it for every bug
#   bug: dict            input: one bug of labels.json, its "places":
#                        [{"file": "stock/alerts.py", "lines": [10]}]
#   requests: list[str]  input: the text of each request that finished
#   issues: list[dict]   input: the issues that the review kept
#   -> str               returns "can't see", "found" or "missed"
def verdict(bug: dict, requests: list[str], issues: list[dict]) -> str:
    # Step 7:

    # can_see starts as False; it turns True once one request holds every file of the bug.
    can_see = False

    # We go through the requests that were really sent, one text each, in their order.
    for text in requests:
        # paths_in() lists the files this request holds ("=== path" lines), and set() makes a set of them.
        held = set(paths_in(text))

        # needed is the set of the files the bug needs: one for a bug inside a file, two for a bug between files.
        #   {... for at in ...}  a short for loop that makes a set
        #   at["file"]           the file of one place: "stock/alerts.py"
        needed = {at["file"] for at in bug["places"]}

        # If the request holds every file the bug needs (`>=` asks "has all of"), the bug could be seen, so we set can_see to True.
        if held >= needed:
            can_see = True

            # One request is enough, so break stops looking at the others.
            break

    # The point of this step: a bug whose files no request held together was never visible, so we return "can't see" and do not blame the model.
    if not can_see:
        return "can't see"

    # We go through the issues that the review kept.
    for issue in issues:
        # is_about() is True when the issue names both files of a bug between files, or a line of a bug in one file; then we return "found".
        if is_about(issue, bug):
            return "found"

    # No issue is about the bug, although a request held its files, so we return "missed".
    return "missed"
