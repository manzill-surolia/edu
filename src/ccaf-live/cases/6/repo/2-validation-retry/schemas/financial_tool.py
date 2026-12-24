"""
The financial record as a strict tool: what a schema can check, and
what it can't.

Nothing runs when Claude calls this tool.
  - The schema describes the record; the call's input is that record.
"""

from __future__ import annotations

from jsonschema import Draft202012Validator

FIGURES = ("totalRevenue", "totalExpenses", "netIncome")  # what the report prints, and what is saved
NUMBER_OR_NULL = {"type": ["number", "null"]}
FIELDS = {
    "totalRevenue": NUMBER_OR_NULL | {
        "description": "Total revenue as printed, in dollars. null when the report gives none."},
    "totalExpenses": NUMBER_OR_NULL | {
        "description": "Total expenses as printed, in dollars, as a positive number. null when the report gives none."},
    "netIncome": NUMBER_OR_NULL | {
        "description": "Net income as printed, in dollars. A loss is negative. Never your own sum. null when the report gives none."},
    "calculatedTotal": NUMBER_OR_NULL | {
        "description": "Your own sum: totalRevenue minus totalExpenses. null when one of them is null."},
    "flags": {"type": "array", "items": {"type": "string"}, "description": (
        "Problems of the report itself: its figures contradict each other, or one can't be read. Empty when there is none. "
        "A figure that the report doesn't give is null and needs no flag.")},
    "extractionConfidence": {"type": "string", "enum": ["high", "medium", "low"],
                             "description": "How sure you are of the three figures."},
}

# Step 1: Define the record as a strict tool: strict JSON schemas via tool use eliminate syntax errors, not wrong sums.
#
#   In FR-101 Claude wrote a net income of 1,500,000 where the report prints 2,000,000: the record has every field and each figure is a number, so it passed schema validation, yet revenue minus expenses is 2,000,000 and the values don't sum.
#
#   Good practice: use a strict tool to guarantee the record's shape, then check its meaning in code, because a schema can't tell a misread number from the right one.
#   Bad practice: treating "fits the schema" as "correct": a net income misread as 1,500,000 is still a number, so it passes and is saved.
#
#   So the tool fixes the shape of the record and nothing more, and the meaning is left to code: TOOL is the extract_financial_data tool, and schema_errors(record) is the shape check that check(record, report) runs first.
TOOL = {
    "name": "extract_financial_data",
    "description": "Record the three figures of one financial report. Use null for a figure the report doesn't give.",
    # "strict": True makes the API hold every call to the schema, so a record always has its fields, each figure a number or null.
    "strict": True,
    # FIELDS makes each figure NUMBER_OR_NULL and every field required; a misread net income is still a number, so it fits.
    "input_schema": {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False},
}


def schema_errors(record: object) -> list[str]:
    """What the schema refuses in a record: a missing field, or text where a number belongs. [] means it fits."""
    found = Draft202012Validator(TOOL["input_schema"]).iter_errors(record)
    return sorted(f"{e.path[0] if e.path else 'record'}: {e.message}" for e in found)
