"""
What each job of the workflow runs: pass 1, pass 2, or the merge.

  python -m ci.job local pr.diff local-issues.json --live
      pass 1, one claude run per file
  python -m ci.job integration pr.diff integration-issues.json --live
      pass 2, one claude run
  python -m ci.job merge pr.diff local-issues.json integration-issues.json
      prints the comment for the pull request;
      exit code 2 when something was not reviewed

The jobs run on different machines.
  - Each pass leaves its result in a file.
  - GitHub hands the files over to the merge.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from claude_env import LIVE
from review.command import run_claude
from review.diff import changed_files
from review.merge import comment, disagreements, merge
from review.multi_pass import Reviewer, quiet


def run_pass(which: str, files: dict, claude, log=quiet) -> dict:
    """The result of one pass: its issues, and what was not reviewed."""
    reviewer = Reviewer(claude, log)
    issues = reviewer.local_pass(files) if which == "local" else reviewer.integration_pass(files)
    return {"issues": issues, "failed": reviewer.failed}


def load(path: str) -> dict:
    """A result file. If it is missing or broken, the whole pass counts as not reviewed."""
    try:
        result = json.loads(Path(path).read_text(encoding="utf-8"))
        return {"issues": [*result["issues"]], "failed": dict(result["failed"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"issues": [], "failed": {path: "no result from this pass"}}


def join(files: dict, local: dict, across: dict) -> tuple[str, int]:
    """The comment, and the exit code."""
    failed = local["failed"] | across["failed"]
    review = merge(local["issues"], across["issues"], files)
    return comment(review, disagreements(review, files), failed), 2 if failed else 0


def main() -> None:
    words = [word for word in sys.argv[1:] if word != "--live"]
    if (words[:1], len(words)) not in ((["local"], 3), (["integration"], 3), (["merge"], 4)):
        sys.exit(__doc__)
    which, diff, *paths = words
    files = changed_files(Path(diff).read_text(encoding="utf-8", errors="replace"))
    if which == "merge":
        text, code = join(files, *map(load, paths))
        print(text, end="")
        sys.exit(code)
    if not LIVE:  # a job that forgets --live must not post scripted findings on a real pull request
        sys.exit("A pass calls real Claude: add --live. To try it without a key: python -m review.multi_pass")
    Path(paths[0]).write_text(json.dumps(run_pass(which, files, run_claude, print)), encoding="utf-8")


if __name__ == "__main__":
    main()
