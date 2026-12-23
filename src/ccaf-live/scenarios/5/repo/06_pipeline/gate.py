"""
The gate: turns the JSON from `claude -p` into pass or fail.

  python gate.py review.json     exit code 0 = pass, 1 = blocking finding, 2 = the review didn't finish

Claude reports, this script decides. The same review always gives the same decision, and the team can
change what blocks a merge here without touching the prompt. Standard library only, so CI needs no install.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BLOCKING = {"high"}


def escape(value: object, in_property: bool = False) -> str:
    """GitHub reads ::commands:: from the log. Escaping keeps text from the review from starting a new one."""
    text = str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if in_property else text


def gate(envelope: dict) -> tuple[int, list[str]]:
    # Step 3: An unfinished run fails the build. Treating "no findings field" as "no findings" would turn
    # every outage into a green tick. After that, only high severity blocks; the rest are notes on the diff.
    if envelope.get("subtype") != "success" or envelope.get("is_error") or not envelope.get("structured_output"):
        why = envelope.get("subtype") or "no output"
        if why == "success":  # an API error and a missing answer both carry this subtype
            why = envelope.get("result") if envelope.get("is_error") else "no structured_output"
        return 2, [f"::error::The review did not finish ({escape(why or 'unknown error')}). Run the job again."]
    findings = envelope["structured_output"]["findings"]
    lines = [f"::{'error' if f['severity'] in BLOCKING else 'warning'} file={escape(f['file'], True)},line={f['line']}"
             f"::{escape(f['issue'])}" for f in findings]
    return int(any(f["severity"] in BLOCKING for f in findings)), lines


if __name__ == "__main__":
    try:
        saved = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # no file, or an empty one because claude never started
        saved = {}
    code, output = gate(saved)
    print("\n".join(output) or "No findings.")
    sys.exit(code)
