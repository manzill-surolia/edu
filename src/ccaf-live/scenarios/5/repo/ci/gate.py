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


def gate(envelope: dict) -> tuple[int, list[str]]:
    """The exit code, and one line per finding that GitHub shows on the diff."""
    # Step 3: Fail the build on an unfinished run; block only on high.
    #   Why: "no findings field" read as "no findings" makes outages green.
    #   - Only high severity blocks a merge.
    #   - The rest are notes on the diff.
    if why := why_unfinished(envelope):
        return 2, [f"::error::The review did not finish ({escape(why)}). Run the job again."]
    findings = envelope["structured_output"]["findings"]
    lines = [f"::{'error' if f['severity'] in BLOCKING else 'warning'} file={escape(f['file'], True)},line={f['line']}"
             f"::{escape(f['issue'])}" for f in findings]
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
