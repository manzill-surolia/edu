"""
The claim record as a tool: the rigid schema, and the flexible one.

The rigid schema rejects valid claims; the flexible one keeps them.
  - Nothing runs when Claude calls one of these tools.
  - The schema describes the record; the call's input is that record.
  - schema_errors() is the check the old system used to reject claims;
    both schemas go through it here.
"""

from __future__ import annotations

from jsonschema import Draft202012Validator, FormatChecker

TOOL_NAME = "extract_claim"

# Step 1: Show the rigid schema: every field required, ISO dates only.
#   Why: it rejects valid claims, and lets an unsettled ISO date through.
#   - A date copied in another format is refused, and so is null.
#   - An ISO date gets through, even when the form gives no date
#     or doesn't settle it.
RIGID_TOOL = {
    "name": TOOL_NAME,
    "description": "Record the data of one insurance claim form.",
    "input_schema": {
        "type": "object",
        "properties": {
            "claimId": {"type": "string", "description": "Unique claim identifier"},
            "claimDate": {"type": "string", "format": "date", "description": "Date claim was filed"},
            "claimAmount": {"type": "number", "description": "Amount claimed"},
            "policyNumber": {"type": "string"},
        },
        "required": ["claimId", "claimDate", "claimAmount", "policyNumber"],
    },
}

# null is written as a type.
# For a value with a format or an enum, null is the 2nd branch of an anyOf.
TEXT_OR_NULL = {"type": ["string", "null"]}
DATE_OR_NULL = {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]}
CONFIDENCE_OR_NULL = {"anyOf": [{"type": "string", "enum": ["certain", "probable", "unclear"]}, {"type": "null"}]}

# Step 2: Make every field but claimId nullable, and ask for the date twice.
#   Why: null is a true answer for a gap, and the two dates can be checked.
#   - The date comes as printed and as ISO.
#   - "unclear" comes with a reason.
FIELDS = {
    "claimId": {"type": "string", "description": "The claim's id as the form prints it, for example CLM-0042."},
    "claimDateRaw": TEXT_OR_NULL | {
        "description": "The date the claim was filed, copied exactly as printed. null when the form gives none."},
    "claimDateNormalized": DATE_OR_NULL | {
        "description": "The same date as YYYY-MM-DD. null when claimDateRaw is null or can mean two dates."},
    "dateConfidence": CONFIDENCE_OR_NULL | {
        "description": "How sure the conversion is, by the date rules. null only when claimDateRaw is null."},
    "dateNote": TEXT_OR_NULL | {
        "description": "Why the date is unclear or missing, in a few words. null when it is neither."},
    "claimAmount": {"type": ["number", "null"], "description": "The amount claimed, not converted. null when not stated."},
    "currencyCode": TEXT_OR_NULL | {
        "description": "The three-letter code the form prints with the amount, for example EUR. null when it prints none."},
    "policyNumber": TEXT_OR_NULL | {"description": "As printed. null when the form gives none."},
}

# Every key is in "required": a gap is a null everyone can see, never a
# missing key. The type is what allows the null.
# strict: true makes the API hold Claude's call to this schema.
FLEXIBLE_TOOL = {
    "name": TOOL_NAME,
    "description": "Record the data of one insurance claim form. Use null for anything the form doesn't state.",
    "strict": True,
    "input_schema": {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False},
}


def schema_errors(tool: dict, record: dict) -> list[str]:
    """What the tool's schema refuses in a record, one line per field. [] means accepted.
    FormatChecker matters: without it, jsonschema reads "format": "date" and checks nothing."""
    found = Draft202012Validator(tool["input_schema"], format_checker=FormatChecker()).iter_errors(record)
    return sorted(f"{e.path[0] if e.path else 'record'}: {e.message}" for e in found)


def may_be_null(tool: dict) -> list[str]:
    """The fields that accept null."""
    fields = tool["input_schema"]["properties"]
    return [name for name, schema in fields.items() if Draft202012Validator(schema).is_valid(None)]
