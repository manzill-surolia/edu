"""
The record_study tool: its JSON schema is the record's format.

One definition for the whole pipeline:
  - a single paper, a retry, a batch of 100 and the human review.
  - Fields a paper may leave out allow null; the rest are required.
"""

from __future__ import annotations


def nullable(kind: str, words: str) -> dict:
    return {"type": [kind, "null"], "description": words + " Null if the document does not state it."}


# Step 1: Make the facts every paper has plain required values.
#   Why: they are always there, so they never need a null.
#   - A list of citations can be empty, so it needs no null either.
ALWAYS = {
    "title": {"type": "string"},
    "cited_works": {"type": "array", "description": "Works the text cites. Empty if none.", "items": {
        "type": "object", "additionalProperties": False, "required": ["author", "year"],
        "properties": {"author": {"type": "string", "description": "First author's family name"},
                       "year": nullable("integer", "Year of the cited work.")}}}}

# Step 2: Give study_type a closed list, with "other" and a detail field.
#   Why: a closed list keeps the data easy to count.
#   - "other" catches what the list missed.
#   - The detail keeps the document's own words: the next type to add.
TYPE = {
    "study_type": {"type": "string",
                   "enum": ["randomized_trial", "cohort", "case_control", "systematic_review", "other"]},
    "study_type_detail": nullable("string", "Only when study_type is other: the document's own words for the "
                                            "design.")}

# Step 3: Let the optional fields be null, but keep them in "required".
#   Why: null then means "looked and not there".
#   - The key always comes back; a missing key would not tell you that.
OPTIONAL = {
    "published": nullable("string", "Publication month as YYYY-MM."),
    "sample_size": nullable("integer", "Number of people in the analysis."),
    "funder": nullable("string", "Who paid for the study."),
    "doi": nullable("string", "The DOI, starting with 10. and without https://doi.org/.")}

FIELDS = {**ALWAYS, **TYPE, **OPTIONAL}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}
TOOL = {"name": "record_study", "strict": True, "input_schema": SCHEMA,
        "description": "Save one study record. Every value must come from the document itself."}
