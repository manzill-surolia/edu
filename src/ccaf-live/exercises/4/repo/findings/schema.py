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


# Step 1: Design structured output for subagents that separates content from metadata, and require it.
#
#   Each finding should include a claim, evidence excerpt, source URL/document name, and publication date, in two parts: the content, what was found, and the metadata, where it came from. Kept apart, a later agent can reword the claim "Two days a week at home cut resignations by 28%." without touching example.org/studies/hybrid-trial or 2025-03-10.
#
#   Good practice: ask subagents for structured output that keeps each claim apart from its source and date, so rewording the claim later can't change where it came from.
#   Bad practice: one free-text line that mixes claim, link and date: when Claude later rewords or merges it, the link or date can be changed or dropped unnoticed.
#
#   So FINDINGS_SCHEMA puts content and metadata in two separate objects, every field required and no others allowed, and ask_for_findings(client, name, brief) makes each research subagent's reply match it.
# obj(**props) makes an object whose fields are all required, and listing(items) a list of them: here, the list of findings.
FINDINGS_SCHEMA = obj(findings=listing(obj(
    # content is what was found: the claim in the subagent's own words, and the evidence copied word for word.
    content=obj(claim={"type": "string", "description": "One claim, in your own words"},
                evidence={"type": "string", "description": "The passage that supports it, copied word for word"}),
    # metadata is where it came from: the source exactly as the tool gave it, and the date, which may be null: "unknown" beats a guess.
    metadata=obj(source={"type": "string", "description": "The address or file name, exactly as the tool gave it"},
                 published={"type": ["string", "null"], "description": "YYYY-MM-DD, null if not stated"}))),
    # Studies that disagree: the subagent that read them reports both, marks it here in conflicts, and picks no side.
    conflicts=listing(obj(
        sources={"type": "array", "items": STRING, "description": "The addresses or file names that disagree about the "
                                                                  "same thing. A change over time is not a conflict"},
        difference={"type": "string", "description": "What may explain it: who was measured, how, when"})))

# What the synthesis subagent must return.
# It names findings by id and never writes a source itself.
STATEMENTS_SCHEMA = obj(statements=listing(obj(
    text={"type": "string", "description": "One or two sentences. Leave sources out: the ids carry them"},
    finding_ids={"type": "array", "items": STRING, "description": "Every finding this statement rests on"})))
