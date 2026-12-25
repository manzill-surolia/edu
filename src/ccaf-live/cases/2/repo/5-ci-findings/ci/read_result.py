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


#   Good practice: give the model a JSON schema for its findings (file, line, a severity from a fixed list), and still validate each result in your own code.

#   Bad practice: accepting a prose review (demo/results/before.txt): 'seems open to SQL injection' has no file or line, so no code can post or check it.

# schema_errors(): one line for each place where data breaks the schema,
# as "files/0/issues/0/line: 'ten' is not of type 'integer'".
#   def schema_errors(...)  makes a function with this name; read_result()
#                           and review_pr.py run it
#   data: object            input: a review, such as structured_output
#   -> list[str]            returns the lines in order; [] when it is good
def schema_errors(data: object) -> list[str]:
    # Step 1:

    # We read the schema file (SCHEMA_FILE) and json.loads turns its text into a dict.
    #   SCHEMA_FILE.read_text(...)  the schema file's text, as one string
    #   json.loads(...)             that text as a dict
    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))

    # We make a validator for that schema (Draft7Validator).
    validator = Draft7Validator(schema)

    # We ask it for every mistake in data, not only the first (iter_errors); each one knows the path to its place.
    errors = validator.iter_errors(data)

    # We start an empty list of lines, one per mistake.
    lines = []

    # We go through the mistakes one at a time.
    for error in errors:
        # We turn each part of the mistake's path into text (map with str): "files", "0", "issues", "0", "line".
        path_parts = map(str, error.absolute_path)

        # We join the parts with "/" into one place: "files/0/issues/0/line".
        place = "/".join(path_parts)

        # If the path is empty, the mistake is in the whole review, and we call the place "review".
        if not place:
            place = "review"

        # We add one line: the place and the mistake's message.
        lines.append(f"{place}: {error.message}")

    # We return the lines in order (sorted), so the same review always gives the same list.
    return sorted(lines)


#   Good practice: check that a headless run ended in success before reading its result; a run stopped early has no review, which is not the same as no issues.

#   Bad practice: reading a run stopped by --max-turns (demo/results/max_turns.json) as an empty review: the pull request passes as clean, SQL injection and all.

# read_result(): the review and "", or None and the reason. A review with
# no issues is a review; a run that failed is not.
#   def read_result(...)        makes a function with this name; main() in
#                               post_comments.py and review_pr.py run it
#   stdout: str                 input: what `claude -p --output-format
#                               json` printed: demo/results/review.json
#   -> tuple[dict | None, str]  returns (review, "") or (None, the reason:
#                               "error_max_turns")
def read_result(stdout: str) -> tuple[dict | None, str]:
    # Step 4:

    # We try to read what `claude -p` printed as JSON (json.loads); this is the envelope with the facts about the run.
    try:
        envelope = json.loads(stdout)

    # If the text is not JSON (json.loads raises ValueError), we return no review (None), with the reason.
    except ValueError:
        return None, "claude printed no JSON"

    # If what was printed is JSON but not an object (a dict), it is not the envelope of a run, and we return None with that reason.
    if not isinstance(envelope, dict):
        return None, "not the JSON of a run"

    # subtype names how the run ended; a limit that stopped it gives a value such as error_max_turns. Only "success" goes on, and anything else is returned as the reason.
    if envelope.get("subtype") != "success":
        return None, str(envelope.get("subtype"))

    # An API or sign-in error can still say "success", so is_error is read too: anything but False gives no review, with the text in result as the reason.
    if envelope.get("is_error") is not False:
        return None, f"is_error: {envelope.get('result')}"

    # If the run has no structured_output, we return no review (None), with the reason.
    if envelope.get("structured_output") is None:
        return None, "no structured_output"

    # We take the review from structured_output, never from the text in result.
    review = envelope["structured_output"]

    # We check the review against the schema once more (schema_errors); a good review gives an empty list.
    errors = schema_errors(review)

    # If the review breaks the schema, we return None and the first mistake, cut to 120 characters ([:120]).
    #   errors[0]  the first line: "files/0/issues/0/line: ..."
    #   [:120]     its first 120 characters, at most
    if errors:
        return None, f"not what the schema says: {errors[0][:120]}"

    # The review is good: we return it with an empty reason.
    return review, ""
