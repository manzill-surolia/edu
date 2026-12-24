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


#   Good practice: ask subagents for structured output that keeps each claim apart from its source and date, so rewording the claim later can't change where it came from.

#   Bad practice: one free-text line that mixes claim, link and date: when the model later rewords or merges it, the link or date can be changed or dropped unnoticed.

# Step 1:

# FINDINGS_SCHEMA (made with obj() and listing()) is a research subagent's output: findings keep content (claim, evidence) apart from metadata (source, date or null); conflicts lists sources at odds.
FINDINGS_SCHEMA = obj(findings=listing(obj(
    content=obj(claim={"type": "string", "description": "One claim, in your own words"},
                evidence={"type": "string", "description": "The passage that supports it, copied word for word"}),
    metadata=obj(source={"type": "string", "description": "The address or file name, exactly as the tool gave it"},
                 published={"type": ["string", "null"], "description": "YYYY-MM-DD, null if not stated"}))),
    conflicts=listing(obj(
        sources={"type": "array", "items": STRING, "description": "The addresses or file names that disagree about the "
                                                                  "same thing. A change over time is not a conflict"},
        difference={"type": "string", "description": "What may explain it: who was measured, how, when"})))

# STATEMENTS_SCHEMA is what the synthesis subagent must return: statements, each with its text and the finding_ids it rests on, so it names findings by id and never writes a source itself.
STATEMENTS_SCHEMA = obj(statements=listing(obj(
    text={"type": "string", "description": "One or two sentences. Leave sources out: the ids carry them"},
    finding_ids={"type": "array", "items": STRING, "description": "Every finding this statement rests on"})))
