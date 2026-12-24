"""
C6.4 · One request for one claim: the same body for both APIs

The Messages API takes these params as they are. A batch takes them too, each with a custom_id beside them. So the route a
claim takes changes the price and the waiting time, never the prompt or the record.
"""

from __future__ import annotations

from claims.reader import Claim
from claude_env import MODEL

LOSS_TYPES = ("water", "fire", "storm", "theft", "glass", "breakdown", "other")
FIELDS = {
    "policy_number": {"type": ["string", "null"], "description": "As printed, for example PC-11872."},
    "loss_date": {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}], "description": "The day the damage happened."},
    "amount_claimed": {"type": ["number", "null"], "description": "The one amount that is claimed, in dollars. Not the price of a single bill."},
    "loss_type": {"anyOf": [{"type": "string", "enum": list(LOSS_TYPES)}, {"type": "null"}], "description": "breakdown: a machine failed."},
}
TOOL = {
    "name": "extract_claim",
    "description": "Record one insurance claim. Use null for a value that the text in front of you doesn't give.",
    "strict": True,
    "input_schema": {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False},
}
SYSTEM = """You extract insurance claims for a claims team. Record what the document says and never guess: a value it doesn't
give is null. A long document can come in parts, marked "part 2 of 3". Then record only what this part says.

Every reply is one call of the extract_claim tool, without text."""
ASK = "Record this claim by calling the extract_claim tool."
FIRMER = "Your whole reply must be one call of the extract_claim tool. No text."

MAX_TOKENS = 8_000
MOST_TOKENS = 16_000  # the SDK sends much more than this only as a stream


def request_params(*content: dict) -> dict:
    """The body of one request. The exam forces the call with tool_choice {"type": "tool", "name": ...}. Newer models, the
    default here too, answer that with a 400 error. So: auto, a strict tool, the demand in words, and a check of the reply."""
    return {"model": MODEL, "max_tokens": MAX_TOKENS, "system": SYSTEM, "tools": [TOOL],
            "tool_choice": {"type": "auto", "disable_parallel_tool_use": True},
            "messages": [{"role": "user", "content": [*content, {"type": "text", "text": ASK}]}]}


def for_text(text: str) -> dict:
    return request_params({"type": "text", "text": f"<claim>\n{text}\n</claim>"})


def for_claim(claim: Claim) -> dict:
    """The request for a whole claim: its text, or the image of a scan."""
    if claim.scan:
        return request_params({"type": "image", "source": {"type": "base64", "media_type": claim.media_type, "data": claim.scan}})
    return for_text(claim.text)


def firmer(params: dict) -> dict:
    """The same request with a clearer demand at the end, after a reply that was only text."""
    content = params["messages"][0]["content"]
    return params | {"messages": [{"role": "user", "content": [*content, {"type": "text", "text": FIRMER}]}]}
