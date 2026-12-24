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


#   Good practice: give Claude a JSON schema for its findings (file, line, a severity from a fixed list), and still validate each result in your own code.

#   Bad practice: accepting a prose review (demo/results/before.txt): 'seems open to SQL injection' has no file or line, so no code can post or check it.

def schema_errors(data: object) -> list[str]:
    """One line per place where `data` breaks the schema, as "files/0/issues/0/line: ..."."""
    # Step 1:

    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    # Draft7Validator(schema).iter_errors(data) finds every mistake, not only the first, each with the path to its place.
    errors = Draft7Validator(schema).iter_errors(data)
    return sorted(f"{'/'.join(map(str, e.absolute_path)) or 'review'}: {e.message}" for e in errors)


#   Good practice: check that a headless run ended in success before reading its result; a run stopped early has no review, which is not the same as no issues.

#   Bad practice: reading a run stopped by --max-turns (demo/results/max_turns.json) as an empty review: the pull request passes as clean, SQL injection and all.

def read_result(stdout: str) -> tuple[dict | None, str]:
    """The review and "", or None and the reason. A review with no issues is a review; a failed run is not."""
    # Step 4:

    try:
        envelope = json.loads(stdout)
    except ValueError:
        return None, "claude printed no JSON"
    # subtype names a limit that stopped the run, such as error_max_turns; only "success" goes on.
    if not isinstance(envelope, dict) or envelope.get("subtype") != "success":
        return None, str(envelope.get("subtype")) if isinstance(envelope, dict) else "not the JSON of a run"
    # An API or sign-in error can still say "success", so is_error is read too; a run with no structured_output gives no review.
    if envelope.get("is_error") is not False:
        return None, f"is_error: {envelope.get('result')}"
    if envelope.get("structured_output") is None:
        return None, "no structured_output"

    # The review comes from structured_output, never from the text in result, and schema_errors(data) checks it once more.
    review = envelope["structured_output"]
    if errors := schema_errors(review):
        return None, f"not what the schema says: {errors[0][:120]}"
    return review, ""
