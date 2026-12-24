"""
What the subagents must return: findings, then statements about them.

  - The small helpers at the top are used for every schema here.
  - All fields are required and no others are allowed.
"""

from __future__ import annotations

STRING = {"type": "string"}


def obj(**props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def listing(items: dict) -> dict:
    return {"type": "array", "items": items}


# Step 1: Define what a research subagent must return.
#   Why: content and metadata are separate objects,
#     so a later agent can reword a claim without touching its source.
#   - The date may be null: better "unknown" than a guess.
FINDINGS_SCHEMA = obj(findings=listing(obj(
    content=obj(claim={"type": "string", "description": "One claim, in your own words"},
                evidence={"type": "string", "description": "The passage that supports it, copied word for word"}),
    metadata=obj(source={"type": "string", "description": "The address or file name, exactly as the tool gave it"},
                 published={"type": ["string", "null"], "description": "YYYY-MM-DD, null if not stated"}))),
    # Studies that disagree: the subagent that read them reports both,
    # marks it here and picks no side.
    conflicts=listing(obj(
        sources={"type": "array", "items": STRING, "description": "The addresses or file names that disagree about the "
                                                                  "same thing. A change over time is not a conflict"},
        difference={"type": "string", "description": "What may explain it: who was measured, how, when"})))

# What the synthesis subagent must return.
# It names findings by id and never writes a source itself.
STATEMENTS_SCHEMA = obj(statements=listing(obj(
    text={"type": "string", "description": "One or two sentences. Leave sources out: the ids carry them"},
    finding_ids={"type": "array", "items": STRING, "description": "Every finding this statement rests on"})))
