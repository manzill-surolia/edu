"""
The record_study tool: its JSON schema is the record's format.

One definition for the whole pipeline:
  - a single paper, a retry, a batch of 100 and the human review.
  - Fields a paper may leave out allow null; the rest are required.
"""

from __future__ import annotations


def nullable(kind: str, words: str) -> dict:
    return {"type": [kind, "null"], "description": words + " Null if the document does not state it."}


# Step 1: Define an extraction tool with a JSON schema: required fields, never null, for the facts every paper has.
#
#   A record has required and optional fields: some facts stand in every paper, like its title, and some a paper may leave out, like who paid for it. A required fact never needs a way to say "missing": the desk trial's title, "Standing desks and afternoon alertness", is simply its first line.
#
#   Good practice: define the output as a strict tool with a JSON schema, the facts every document has marked required, so each record has the fields your code reads.
#   Bad practice: asking for JSON in the prompt text alone: Claude may rename a field or leave one out, and the code that reads the record breaks.
#
#   So the facts every paper has go into ALWAYS as values that can never be null, and SCHEMA and TOOL at the end of this file join them with TYPE and OPTIONAL into the record_study tool.
ALWAYS = {
    # title is a plain string: every paper has a title, so it never needs a null.
    "title": {"type": "string"},
    # cited_works is a list, empty when a paper cites nothing (like light-trial), so it needs no null either.
    "cited_works": {"type": "array", "description": "Works the text cites. Empty if none.", "items": {
        "type": "object", "additionalProperties": False, "required": ["author", "year"],
        "properties": {"author": {"type": "string", "description": "First author's family name"},
                       # A cited work's year may be missing, so nullable("integer", words) lets it be null.
                       "year": nullable("integer", "Year of the cited work.")}}}}

# Step 2: Give study_type an enum with an "other" + detail string pattern.
#
#   A fixed list of study types, an enum, keeps the data easy to count: every randomised trial is stored as randomized_trial, however the paper words it. But papers come in more designs than any list holds: nap-diary is a diary study, which is not on the list, and without a way out Claude would have to file it under a wrong type.
#
#   Good practice: end a closed list (an enum) with an "other" value and a detail field, so Claude never has to file an unusual case under a wrong category.
#   Bad practice: a closed enum with no way out: a diary study has to be stored as a trial or a cohort, and your counts are quietly wrong.
#
#   So the enum ends with "other", and study_type_detail keeps the paper's own words ("diary study") for it: TYPE holds both fields, and nullable("string", words) lets the detail be null for a listed type.
TYPE = {
    # The closed list: the four designs we count, and other for everything else.
    "study_type": {"type": "string",
                   "enum": ["randomized_trial", "cohort", "case_control", "systematic_review", "other"]},
    # The detail is string or null, and its description asks Claude to fill it only when study_type is other.
    "study_type_detail": nullable("string", "Only when study_type is other: the document's own words for the "
                                            "design.")}

# Step 3: Add nullable fields for information that may not exist in source documents.
#
#   Some facts are simply not in every paper: light-trial is a short summary that gives no sample size, no funder and no DOI. If the schema demanded an integer for sample_size, Claude could only obey by making a number up. A field that may be null lets it say "not in the document" instead.
#
#   Good practice: let a field that a document may not state be null, and say so in its description, so Claude can answer "not there" instead of inventing a value.
#   Bad practice: a required number for a fact the text may lack: the schema leaves Claude no honest answer, so it may make a number up.
#
#   So every field of OPTIONAL is made by nullable(kind, words), which allows the type or null, and SCHEMA still lists it in "required", so the key always comes back and null means "looked, and not there".
OPTIONAL = {
    # nullable(kind, words) gives each field the type [kind, "null"] and adds to its description: Null if the document does not state it.
    "published": nullable("string", "Publication month as YYYY-MM."),
    "sample_size": nullable("integer", "Number of people in the analysis."),
    "funder": nullable("string", "Who paid for the study."),
    # Like published's YYYY-MM, the DOI's description sets one format: it starts with 10., without https://doi.org/.
    "doi": nullable("string", "The DOI, starting with 10. and without https://doi.org/.")}

FIELDS = {**ALWAYS, **TYPE, **OPTIONAL}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}
TOOL = {"name": "record_study", "strict": True, "input_schema": SCHEMA,
        "description": "Save one study record. Every value must come from the document itself."}
