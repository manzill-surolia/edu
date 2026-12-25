"""
Reads one review: did it finish, and what did it find?

  python -m review.findings review.json
      the CI job: one comment line per finding,
      exit code 2 if the review didn't finish

`claude -p --output-format json` prints an envelope.
  - The review is in its structured_output field.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

LEVEL = {"CRITICAL": "error", "HIGH": "warning", "MEDIUM": "notice"}  # how GitHub shows it on the diff


def why_unfinished(envelope: object) -> str | None:
    """A reason not to use this review, or None. An API error still says "success" in subtype, so look at is_error too."""
    if not isinstance(envelope, dict) or not envelope:
        return "no output"
    if envelope.get("subtype") != "success":
        return str(envelope.get("subtype"))  # for example error_max_turns
    if envelope.get("is_error"):
        return f"error: {envelope.get('result')}"
    review = envelope.get("structured_output")
    if not isinstance(review, dict) or not isinstance(review.get("issues"), list):
        return "no structured_output"  # for example, Claude declined the request
    return None


#   Good practice: Check a Claude Code run's subtype and is_error before reading structured_output, so a run that failed is never read as "found nothing".

#   Bad practice: Reading a run that stopped at error_max_turns as an empty list posts "No issues found", and the broken run scores as the best review.

# findings(): the issues of a finished review, or None when it did not finish.
#   def findings(...)     makes a function with this name; review() in
#                         evals/compare.py and main() below call it
#   envelope: dict        input: what claude -p printed,
#                         {"subtype": "success", "structured_output": ...}
#   -> list[dict] | None  returns the review's issues, or None
def findings(envelope: dict) -> list[dict] | None:
    # Step 6:

    # If why_unfinished() gives a reason (subtype not "success", is_error, no structured_output), the run failed, so we return None and never read it as "found nothing".
    if why_unfinished(envelope):
        return None

    # We return the "issues" list inside structured_output: the review's findings, maybe an empty list.
    #   envelope["structured_output"]  the review, in the schema's shape
    #   ["issues"]                     its list of findings
    return envelope["structured_output"]["issues"]


def escape(value: object, in_property: bool = False) -> str:
    """GitHub reads ::commands:: in the log. Escaped, the text of a review can't start another one."""
    text = str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if in_property else text


def as_comment(finding: dict) -> str:
    """The line that makes GitHub show the finding on the diff."""
    at = finding["location"]
    return (f"::{LEVEL[finding['severity']]} file={escape(at['file'], True)},line={at['line']},"
            f"title={escape(finding['severity'] + ' ' + finding['category'], True)}"
            f"::{escape(finding['explanation'] + ' Fix: ' + finding['suggested_fix'])}")


def main() -> None:
    try:
        envelope = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (IndexError, OSError, ValueError):  # no file, or an empty one because claude never started
        envelope = {}
    found = findings(envelope)
    if found is None:
        print(f"::error::The review did not finish ({escape(why_unfinished(envelope))}). Run the job again.")
        sys.exit(2)
    print("\n".join(as_comment(f) for f in found) or "No issues found.")


if __name__ == "__main__":
    main()
