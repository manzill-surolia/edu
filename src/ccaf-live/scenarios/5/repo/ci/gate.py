"""
The gate: turn the JSON from `claude -p` into pass or fail.

Claude reports, this script decides.
  - The same review always gives the same decision.
  - The team changes what blocks a merge here, not in the prompt.
  - Standard library only, so CI needs no install.

Run:
  python -m ci.gate review.json
      exit code 0 = pass, 1 = blocking finding,
      2 = the review didn't finish
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from review.headless import why_unfinished

BLOCKING = {"high"}

# A Verdict: the exit code, then the lines that GitHub shows on the diff.
Verdict = tuple[int, list[str]]


def escape(value: object, in_property: bool = False) -> str:
    """GitHub reads ::commands:: from the log. Escaping keeps text from the review from starting a new one."""
    text = str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if in_property else text


#   Good practice: Let the model report and let code decide: block the merge by a fixed rule in a script, and fail any review that did not finish.

#   Bad practice: Asking the model in the prompt whether to block the merge: the verdict can change from run to run, and changing the rule means editing a prompt.

# gate(): turns one review into the exit code of the check and the lines that GitHub shows on the diff.
#   def gate(...)   makes a function with this name; main() below and
#                   ci/pipeline.py run it
#   envelope: dict  input: the JSON that claude -p saved, review.json;
#                   its findings are in envelope["structured_output"]
#   -> Verdict      returns two things: the exit code, 0, 1 or 2, and
#                   the lines, "::error file=shop/payments.py,line=16::..."
def gate(envelope: dict) -> Verdict:
    # Step 3:

    # We ask why_unfinished() for the reason the review can't be used; it gives None when the review finished with data.
    why = why_unfinished(envelope)

    # A run that did not finish must never look like a run that found nothing, so if there is a reason, we stop here with exit code 2.
    if why:
        # We write one ::error line that asks to run the job again; escape() keeps the reason from starting a GitHub command.
        #   f"..."       a text with a value in each { }
        #   escape(why)  the reason, made safe: "is_error: API ..."
        line = f"::error::The review did not finish ({escape(why)}). Run the job again."

        # We return exit code 2 and a list with that one line.
        return 2, [line]

    # We read findings only from a finished run: first the review itself, envelope["structured_output"].
    review = envelope["structured_output"]

    # We then take its list of findings, review["findings"]: each one a dict with severity, file, line and issue.
    findings = review["findings"]

    # We start with an empty list of lines for the CI log.
    lines = []

    # We go through the findings one at a time, in their order.
    for finding in findings:
        # The rule that blocks lives here, in code: if the finding's severity is in BLOCKING ("high"), its line is an error.
        if finding["severity"] in BLOCKING:
            kind = "error"
        else:
            # If not, its line is only a warning: a note, not a blocker.
            kind = "warning"

        # We escape the finding's file name; True also escapes ":" and ",", which mean something in a command's properties.
        file = escape(finding["file"], True)

        # We read the number of the line that the finding points at: 16.
        line_number = finding["line"]

        # We escape the finding's issue, the text from the review, so it can't start a command of its own.
        issue = escape(finding["issue"])

        # We append one line that GitHub shows on the diff, next to the code.
        #   f"::{kind} ..."     "::error" or "::warning", a GitHub command
        #   file={file}         the file it is about: shop/payments.py
        #   line={line_number}  the line in that file: 16
        #   ::{issue}           what is wrong, in the review's words
        lines.append(f"::{kind} file={file},line={line_number}::{issue}")

    # We go through the findings again, to find one that blocks the merge.
    for finding in findings:
        # If a finding's severity is in BLOCKING, we return exit code 1 at once: the check fails.
        if finding["severity"] in BLOCKING:
            return 1, lines

    # No finding blocks, so we return exit code 0: the check passes, and the rest are notes, not blockers.
    return 0, lines


def main() -> None:
    if len(sys.argv) != 2:
        print("usage: python -m ci.gate review.json", file=sys.stderr)
        sys.exit(2)
    try:
        saved = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # no file, or an empty one because claude never started
        saved = {}
    code, output = gate(saved)
    print("\n".join(output) or "No findings.")
    sys.exit(code)


if __name__ == "__main__":
    main()
