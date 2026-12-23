"""
C2.5 · Reads what `claude -p --output-format json` printed: a review, or the reason why there is none

  read_result(stdout)    (review, "") or (None, why this run can't be used)
  schema_errors(data)    what is wrong with a review, compared with .claude/schemas/pr-review-schema.json

The printed JSON is an envelope: facts about the run, with the review inside it in `structured_output`. The field
`result` holds Claude's answer as text, whatever it is. A script never reads the review from there.
"""

from __future__ import annotations

import json

from jsonschema import Draft7Validator

from ci.claude_cli import SCHEMA_FILE


def schema_errors(data: object) -> list[str]:
    """One line per place where `data` breaks the schema, as "files/0/issues/0/line: ..."."""
    # Step 1: The schema is the contract between Claude and our script: which fields an issue has, which are required,
    # and the short lists for severity and category. Claude Code checks a result against it and asks Claude again
    # when it doesn't fit. We check the file once more, because it is only a file when it gets here.
    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = Draft7Validator(schema).iter_errors(data)
    return sorted(f"{'/'.join(map(str, e.absolute_path)) or 'review'}: {e.message}" for e in errors)


def read_result(stdout: str) -> tuple[dict | None, str]:
    """The review and "", or None and the reason. A review with no issues is a review; a failed run is not."""
    # Step 4: Look at the run before the review. subtype names a limit that stopped it. An API or sign-in error still
    # says "success" there, so is_error is read too. A run that Claude declined has no structured_output at all.
    # None of these is "no issues found", so none of them returns an empty review.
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
