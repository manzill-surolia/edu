"""
E3.5 · The same tool with a confidence score per field, for the human review
"""

from __future__ import annotations

from schemas.study_record import FIELDS, SCHEMA, TOOL

SCORED = ("study_type", "published", "sample_size", "funder")

# Step 1: One number per field, inside the same tool call. A strict schema can't limit it to 0-1 (minimum is not
# supported), so the description says it. A null needs a score as well: "not stated" can be wrong too.
CONFIDENCE = {"type": "object", "additionalProperties": False, "required": list(SCORED),
              "description": "For each field, 0 to 1: how sure you are that the value, or null, is what the "
                             "document says.",
              "properties": {f: {"type": "number"} for f in SCORED}}
SCORED_TOOL = {**TOOL, "input_schema": {**SCHEMA, "properties": {**FIELDS, "confidence": CONFIDENCE},
                                        "required": [*FIELDS, "confidence"]}}
