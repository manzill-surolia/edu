"""
The rules a record must pass, and what kind of error each broken rule is.

  - The kind decides what a retry can do about it.
  - A Pydantic model could hold the same rules;
    its ValidationError text would then go into the retry.
"""

from __future__ import annotations

from jsonschema import Draft202012Validator

from extraction.verify import not_in_source
from schemas.study_record import FIELDS, SCHEMA

# Step 1: Check the rules the tool schema doesn't enforce.
#   Why: the schema lets these values through, so code must catch them.
#   - These three are JSON Schema and run through jsonschema.
#   - The last rule in problems() compares two fields: plain code.
RULES = {**SCHEMA, "properties": {
    **FIELDS,
    "published": {"type": ["string", "null"], "pattern": r"^\d{4}-(0[1-9]|1[0-2])$"},
    "sample_size": {"type": ["integer", "null"], "minimum": 1},
    "doi": {"type": ["string", "null"], "pattern": r"^10\.\d{4,}/\S+$"}}}


def problems(found: dict, document: str) -> dict[str, tuple[str, str]]:
    """Every rule the record breaks: {field: (kind, message)}. The kind decides what a retry can do about it."""
    errors = {}
    for field in not_in_source(found, document):
        errors[field] = ("invented", f"{found[field]!r} does not appear in the document")
    for e in sorted(Draft202012Validator(RULES).iter_errors(found), key=lambda e: str(list(e.path))):
        errors[str(e.path[0]) if e.path else "record"] = ("format", e.message)
    if found.get("study_type") == "randomized_trial" and found.get("sample_size") is None:
        errors["sample_size"] = ("missing", "a randomized trial needs a sample size, but this is null")
    return errors
