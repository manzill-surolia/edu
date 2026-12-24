"""
The record of a claim: which fields each claim type has, and the JSON schema Claude's answer has to fit.

The schema makes sure that every field comes with a confidence. It can't make the confidence mean anything: that is the
work of calibration/. It can't even say "from 0 to 1", because structured outputs take no minimum and maximum.
"""

from __future__ import annotations

FIELDS = {
    "medical": ("claimAmount", "dateOfLoss", "policyNumber"),
    "property": ("claimAmount", "dateOfLoss", "policyNumber"),
    "vehicle": ("claimAmount", "dateOfLoss", "vehicleMake", "vehicleModel"),
}
FLAGS = ("amount_is_range", "amount_missing", "date_missing", "date_unclear", "other")


def closed(properties: dict, **more) -> dict:
    """An object with exactly these keys, all of them required: a gap is a null that everyone can see."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False, **more}


VEHICLE = closed({
    "claimAmount": {"type": ["number", "null"], "description": "The one amount that is claimed, in dollars."},
    "dateOfLoss": {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}], "description": "The day the damage happened."},
    "vehicleMake": {"type": ["string", "null"]},
    "vehicleModel": {"type": ["string", "null"], "description": "The full name of the model, without year and trim level."},
    "confidence": closed({name: {"type": "number"} for name in FIELDS["vehicle"]}, description="From 0 to 1, for each field."),
    "flags": {"type": "array", "items": {"type": "string", "enum": list(FLAGS)}, "description": "Why a field is null. Empty when none is."},
})
