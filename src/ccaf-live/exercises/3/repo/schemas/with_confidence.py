"""
The record_study tool plus a 0-1 confidence score for four fields.

  - review/routing.py uses the scores to pick what a person checks.
"""

from __future__ import annotations

from schemas.study_record import FIELDS, SCHEMA, TOOL

SCORED = ("study_type", "published", "sample_size", "funder")

#   Good practice: ask for a confidence score per field inside the same tool call, so a person checks only the doubtful values; calibrate the scores on labelled data first.

#   Bad practice: one score for the whole record: one doubtful month sends every field to a person, and values that were plain to read get checked again.

# Step 1:

# CONFIDENCE asks for a number from 0 to 1 for each field in SCORED, all required; its description says the score is for the value or the null, so a field the model left empty is scored as well.
CONFIDENCE = {"type": "object", "additionalProperties": False, "required": list(SCORED),
              "description": "For each field, 0 to 1: how sure you are that the value, or null, is what the "
                             "document says.",
              "properties": {f: {"type": "number"} for f in SCORED}}

# SCORED_TOOL is TOOL from schemas/study_record.py with confidence added to its properties and to its required list.
#   {**TOOL, "input_schema": ...}  TOOL's keys, with a new input_schema
#   {**SCHEMA, ...}                SCHEMA, with new properties and required
#   {**FIELDS, "confidence": ...}  every field, then confidence
#   [*FIELDS, "confidence"]        every field's name, then "confidence"
SCORED_TOOL = {**TOOL, "input_schema": {**SCHEMA, "properties": {**FIELDS, "confidence": CONFIDENCE},
                                        "required": [*FIELDS, "confidence"]}}
