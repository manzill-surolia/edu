"""For ci/review_pr.py and the tests: pull request 87, and a scripted result for each way a run can end.

The files in results/ were written by hand in the shape that `claude -p` prints, so their cost and time fields are 0."""

from pathlib import Path

from ci.diff_lines import load

HERE = Path(__file__).resolve().parent
TITLE = "Customers can sign in and cancel a booking"
REPO, NUMBER = "wheelhouse/bookings", 87
COMMIT = "87c0ffee" * 5  # the last commit of the pull request, invented
DIFF = load(HERE.parent / "pull_request" / "change.diff")


def scripted(name: str) -> str:
    """What the command printed: "review.json" with a schema, "before.txt" without."""
    return (HERE / "results" / name).read_text(encoding="utf-8")


# Runs that ended in another way, for step 4: what happened, and the file with the result.
OTHER_RUNS = {
    "stopped by --max-turns": "max_turns.json",
    "could not sign in": "sign_in.json",
    "JSON by prompt only": "prompt_only.json",
    "nothing to report": "no_issues.json",
}
