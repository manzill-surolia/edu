"""
E3.1 · The extraction tool: its JSON schema is the output format

The whole pipeline shares this one definition: a single paper, a retry, a batch of 100 and the human review.
"""

from __future__ import annotations


def nullable(kind: str, words: str) -> dict:
    return {"type": [kind, "null"], "description": words + " Null if the document does not state it."}


# Step 1: Facts every paper has are plain required values. A list of citations can be empty, so it needs no null.
ALWAYS = {
    "title": {"type": "string"},
    "cited_works": {"type": "array", "description": "Works the text cites. Empty if none.", "items": {
        "type": "object", "additionalProperties": False, "required": ["author", "year"],
        "properties": {"author": {"type": "string", "description": "First author's family name"},
                       "year": nullable("integer", "Year of the cited work.")}}}}

# Step 2: A closed list keeps the data easy to count. "other" catches what the list missed, and the detail field
# keeps the document's own words, so you can see which type to add next.
TYPE = {
    "study_type": {"type": "string",
                   "enum": ["randomized_trial", "cohort", "case_control", "systematic_review", "other"]},
    "study_type_detail": nullable("string", "Only when study_type is other: the document's own words for the "
                                            "design.")}

# Step 3: The optional fields. They allow null but still sit in "required", so the key always comes back: null then
# means "looked and not there", which a missing key would not tell you.
OPTIONAL = {
    "published": nullable("string", "Publication month as YYYY-MM."),
    "sample_size": nullable("integer", "Number of people in the analysis."),
    "funder": nullable("string", "Who paid for the study."),
    "doi": nullable("string", "The DOI, starting with 10. and without https://doi.org/.")}

FIELDS = {**ALWAYS, **TYPE, **OPTIONAL}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}
TOOL = {"name": "record_study", "strict": True, "input_schema": SCHEMA,
        "description": "Save one study record. Every value must come from the document itself."}
