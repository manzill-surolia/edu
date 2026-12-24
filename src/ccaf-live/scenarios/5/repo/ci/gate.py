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


def escape(value: object, in_property: bool = False) -> str:
    """GitHub reads ::commands:: from the log. Escaping keeps text from the review from starting a new one."""
    text = str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if in_property else text


#   Good practice: Let the model report and let code decide: block the merge by a fixed rule in a script, and fail any review that did not finish.

#   Bad practice: Asking the model in the prompt whether to block the merge: the verdict can change from run to run, and changing the rule means editing a prompt.

# We define gate(): it turns one review envelope into the exit code and one line per finding that GitHub shows on the diff (-> tuple[int, list[str]]).
def gate(envelope: dict) -> tuple[int, list[str]]:
    # Step 3:

    # If why_unfinished() gives a reason (`:=` keeps it in why), the review did not finish: we return exit code 2 and one ::error line that asks to run the job again.
    if why := why_unfinished(envelope):
        return 2, [f"::error::The review did not finish ({escape(why)}). Run the job again."]

    # Only a finished run's findings are read, from envelope["structured_output"]["findings"].
    findings = envelope["structured_output"]["findings"]

    # Each finding becomes a ::error line (severity in BLOCKING) or a ::warning line, with its file and line, shown on the diff; escape() keeps review text from starting a command.
    lines = [f"::{'error' if f['severity'] in BLOCKING else 'warning'} file={escape(f['file'], True)},line={f['line']}"
             f"::{escape(f['issue'])}" for f in findings]

    # The exit code is 1 when any finding's severity is in BLOCKING (high), else 0 (int() turns True or False into 1 or 0): the rest are notes, not blockers.
    return int(any(f["severity"] in BLOCKING for f in findings)), lines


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
