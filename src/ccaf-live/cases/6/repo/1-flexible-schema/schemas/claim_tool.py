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

# Step 1: Keep the old schema to show the root cause: rigid required fields, no "unclear" option for ambiguous values.
#
#   A scanned form prints its date as 01/15/2024 and an old claim card has no amount yet: both are valid claims, but a schema that wants every field filled and every date in ISO format (2024-01-15) refuses them, and a form with no date at all pushes Claude to make one up so that the record fits.
#
#   Good practice: require only the fields every document really has, and offer an "unclear" value for what can be read two ways, so Claude never has to force a value to fit.
#   Bad practice: requiring every field and one strict format, as RIGID_TOOL does: valid claims are rejected, and a form with no date gets a made-up one so the record passes.
#
#   So the run first shows what the old schema does to the eight claims: RIGID_TOOL holds it unchanged, and try_rigid(client, form, system) checks each record with schema_errors(tool, record).
RIGID_TOOL = {
    "name": TOOL_NAME,
    "description": "Record the data of one insurance claim form.",
    "input_schema": {
        "type": "object",
        "properties": {
            "claimId": {"type": "string", "description": "Unique claim identifier"},
            # "format": "date" lets only an ISO date such as 2024-01-15 through, so 01/15/2024 or Jan 15, 2024 is refused.
            "claimDate": {"type": "string", "format": "date", "description": "Date claim was filed"},
            # No field allows null: a claim card that gives no amount yet fails on claimAmount.
            "claimAmount": {"type": "number", "description": "Amount claimed"},
            "policyNumber": {"type": "string"},
        },
        # All four fields are required, and there is no "unclear" value, so a date nobody can settle still has to be a date.
        "required": ["claimId", "claimDate", "claimAmount", "policyNumber"],
    },
}

# null is written as a type.
# For a value with a format or an enum, null is the 2nd branch of an anyOf.
TEXT_OR_NULL = {"type": ["string", "null"]}
DATE_OR_NULL = {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]}
CONFIDENCE_OR_NULL = {"anyOf": [{"type": "string", "enum": ["certain", "probable", "unclear"]}, {"type": "null"}]}

# Step 2: Make fields nullable rather than required when source variance is expected, and capture the raw date.
#
#   Three sources print the same day as 2024-01-15, 01/15/2024 or Jan 15, 2024, and some forms print no date or no amount at all: when a field may be null, Claude can say "the form doesn't say" instead of inventing a value, and a date copied as printed lets us check its conversion later.
#
#   Good practice: allow null for any field the source may lack, and ask Claude to copy the raw text beside each converted value, so code can check the conversion.
#   Bad practice: asking only for the converted value: when it is wrong nothing shows what the form printed, and a field the form lacks gets a likely value instead of null.
#
#   So only claimId must hold a value, and the date comes twice, as printed and as ISO, with a confidence: FIELDS lists the fields of FLEXIBLE_TOOL, and may_be_null(tool) finds the seven that accept null.
FIELDS = {
    # claimId is the one value every claim has, so it stays a plain string that can't be null.
    "claimId": {"type": "string", "description": "The claim's id as the form prints it, for example CLM-0042."},
    # TEXT_OR_NULL: claimDateRaw is the date copied exactly as printed, such as "Jan 15, 2024", or null when there is none.
    "claimDateRaw": TEXT_OR_NULL | {
        "description": "The date the claim was filed, copied exactly as printed. null when the form gives none."},
    # DATE_OR_NULL: the same date as YYYY-MM-DD, or null when it can mean two days, such as 03/04/2024.
    "claimDateNormalized": DATE_OR_NULL | {
        "description": "The same date as YYYY-MM-DD. null when claimDateRaw is null or can mean two dates."},
    # CONFIDENCE_OR_NULL gives the "unclear" option for ambiguous values, beside certain and probable.
    "dateConfidence": CONFIDENCE_OR_NULL | {
        "description": "How sure the conversion is, by the date rules. null only when claimDateRaw is null."},
    # An unclear or missing date comes with a reason in dateNote, which a person reads.
    "dateNote": TEXT_OR_NULL | {
        "description": "Why the date is unclear or missing, in a few words. null when it is neither."},
    # The amount, the currency and the policy number may be null too, so a card with no amount yet is kept.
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
