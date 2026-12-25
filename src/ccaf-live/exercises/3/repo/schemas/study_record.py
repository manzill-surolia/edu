"""
The record_study tool: its JSON schema is the record's format.

One definition for the whole pipeline:
  - a single paper, a retry, a batch of 100 and the human review.
  - Fields a paper may leave out allow null; the rest are required.
"""

from __future__ import annotations


def nullable(kind: str, words: str) -> dict:
    return {"type": [kind, "null"], "description": words + " Null if the document does not state it."}


#   Good practice: define the output as a strict tool with a JSON schema, the facts every document has marked required, so each record has the fields your code reads.

#   Bad practice: asking for JSON in the prompt text alone: the model may rename a field or leave one out, and the code that reads the record breaks.

# Step 1:

# ALWAYS holds what every paper has: title, a plain string that is never null, and cited_works, a list of {author, year}, empty when a paper cites nothing; only a cited year may be null.
ALWAYS = {
    "title": {"type": "string"},
    "cited_works": {"type": "array", "description": "Works the text cites. Empty if none.", "items": {
        "type": "object", "additionalProperties": False, "required": ["author", "year"],
        "properties": {"author": {"type": "string", "description": "First author's family name"},
                       "year": nullable("integer", "Year of the cited work.")}}}}

#   Good practice: end a closed list (an enum) with an "other" value and a detail field, so the model never has to file an unusual case under a wrong category.

#   Bad practice: a closed enum with no way out: a diary study has to be stored as a trial or a cohort, and your counts are quietly wrong.

# Step 2:

# TYPE holds study_type, a closed list (enum) of the four designs we count plus other, and study_type_detail, string or null, whose description asks for it only when study_type is other.
TYPE = {
    "study_type": {"type": "string",
                   "enum": ["randomized_trial", "cohort", "case_control", "systematic_review", "other"]},
    "study_type_detail": nullable("string", "Only when study_type is other: the document's own words for the "
                                            "design.")}

#   Good practice: let a field that a document may not state be null, and say so in its description, so the model can answer "not there" instead of inventing a value.

#   Bad practice: a required number for a fact the text may lack: the schema leaves the model no honest answer, so it may make a number up.

# Step 3:

# OPTIONAL holds what a paper may leave out: nullable(kind, words) gives each field the type [kind, "null"] and adds "Null if the document does not state it." to its description.
OPTIONAL = {
    "published": nullable("string", "Publication month as YYYY-MM."),
    "sample_size": nullable("integer", "Number of people in the analysis."),
    "funder": nullable("string", "Who paid for the study."),
    "doi": nullable("string", "The DOI, starting with 10. and without https://doi.org/.")}

# We merge the three groups into FIELDS, one dict with every field.
#   {**ALWAYS, ...}  a new dict: ALWAYS's keys, then TYPE's, then OPTIONAL's
#   **               lays a dict out key by key
FIELDS = {**ALWAYS, **TYPE, **OPTIONAL}

# SCHEMA is the record's JSON schema: an object with these properties, every one of them required (a nullable one may still be null), and no other key (additionalProperties False).
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}

# TOOL is the record_study tool: "strict": True holds the model's tool input to SCHEMA, and its description says every value must come from the document.
TOOL = {"name": "record_study", "strict": True, "input_schema": SCHEMA,
        "description": "Save one study record. Every value must come from the document itself."}
