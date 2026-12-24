"""
Reads what `claude -p --output-format json` printed: a review, or why not.

  read_result(stdout)    (review, "") or (None, why this run can't be used)
  schema_errors(data)    what is wrong with a review, against the schema

The printed JSON is an envelope: facts about the run.
  - The review is inside it, in `structured_output`.
  - `result` holds Claude's answer as text, whatever it is:
    a script never reads the review from there.
"""

from __future__ import annotations

import json

from jsonschema import Draft7Validator

from ci.claude_cli import SCHEMA_FILE


def schema_errors(data: object) -> list[str]:
    """One line per place where `data` breaks the schema, as "files/0/issues/0/line: ..."."""
    # Step 1: Check the review against the JSON schema, once more.
    #   Why: the schema is the contract between Claude and our script.
    #   - It fixes an issue's fields, and the lists for severity and category.
    #   - Claude Code checks it and asks Claude again when it doesn't fit.
    #   - We check once more: by the time it gets here, it is only a file.
    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = Draft7Validator(schema).iter_errors(data)
    return sorted(f"{'/'.join(map(str, e.absolute_path)) or 'review'}: {e.message}" for e in errors)


def read_result(stdout: str) -> tuple[dict | None, str]:
    """The review and "", or None and the reason. A review with no issues is a review; a failed run is not."""
    # Step 4: Check that the run finished before reading the review.
    #   Why: a failed run is not "no issues found", so it gives no review.
    #   - subtype names a limit that stopped it.
    #   - An API or sign-in error still says "success": read is_error too.
    #   - A run that Claude declined has no structured_output at all.
    try:
        envelope = json.loads(stdout)
    except ValueError:
        return None, "claude printed no JSON"
    if not isinstance(envelope, dict) or envelope.get("subtype") != "success":
        return None, str(envelope.get("subtype")) if isinstance(envelope, dict) else "not the JSON of a run"
    if envelope.get("is_error") is not False:
        return None, f"is_error: {envelope.get('result')}"
    if envelope.get("structured_output") is None:
        return None, "no structured_output"

    review = envelope["structured_output"]
    if errors := schema_errors(review):
        return None, f"not what the schema says: {errors[0][:120]}"
    return review, ""
