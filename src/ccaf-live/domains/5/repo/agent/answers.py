"""
One question to Claude and one answer, without tools: as plain text, or in a fixed shape (structured outputs).

A fixed shape guarantees the fields and their types. It does not check a length or whether a value is true: the program
that asks does that. No usable answer comes back as None, and the caller must not take that for "nothing found".
"""

from __future__ import annotations

import json

from agent.loop import words
from claude_env import MODEL

TEXT = {"type": "string"}


def shape(**fields) -> dict:
    """An object with exactly these fields, all required."""
    return {"type": "object", "properties": fields, "required": [*fields], "additionalProperties": False}


def list_of(item: dict) -> dict:
    return {"type": "array", "items": item}


def ask(client, system: str, message: str) -> str | None:
    response = client.messages.create(model=MODEL, max_tokens=16000, system=system, messages=[{"role": "user", "content": message}])
    return words(response).strip() or None if response.stop_reason == "end_turn" else None


def ask_in_shape(client, system: str, message: str, wanted: dict) -> dict | None:
    response = client.messages.create(model=MODEL, max_tokens=16000, system=system, messages=[{"role": "user", "content": message}],
                                      output_config={"format": {"type": "json_schema", "schema": wanted}})
    try:
        answer = json.loads(words(response)) if response.stop_reason == "end_turn" else None
    except ValueError:
        return None
    return answer if isinstance(answer, dict) and all(key in answer for key in wanted["required"]) else None
