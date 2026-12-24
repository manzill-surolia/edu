"""
The record_study tool plus a 0-1 confidence score for four fields.

  - review/routing.py uses the scores to pick what a person checks.
"""

from __future__ import annotations

from schemas.study_record import FIELDS, SCHEMA, TOOL

SCORED = ("study_type", "published", "sample_size", "funder")

# Step 1: Ask for a confidence per field, inside the same tool call.
#   Why: a person then checks one value, not the whole record.
#   - A strict schema can't limit it to 0-1 (no minimum),
#     so the description says it.
#   - A null needs a score too: "not stated" can be wrong as well.
CONFIDENCE = {"type": "object", "additionalProperties": False, "required": list(SCORED),
              "description": "For each field, 0 to 1: how sure you are that the value, or null, is what the "
                             "document says.",
              "properties": {f: {"type": "number"} for f in SCORED}}
SCORED_TOOL = {**TOOL, "input_schema": {**SCHEMA, "properties": {**FIELDS, "confidence": CONFIDENCE},
                                        "required": [*FIELDS, "confidence"]}}
