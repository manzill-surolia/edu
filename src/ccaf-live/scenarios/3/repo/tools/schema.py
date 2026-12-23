"""Small helpers that write JSON schemas: for a tool's input, and for a reply that must be JSON."""

from __future__ import annotations

TEXT = {"type": "string"}
IDS = {"type": "array", "items": TEXT}


def obj(**props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def tool(name: str, description: str, /, **props: dict) -> dict:
    """A tool definition for the Messages API. strict: the input always matches the schema."""
    return {"name": name, "description": description, "strict": True, "input_schema": obj(**props)}


def json_format(**props: dict) -> dict:
    """Structured output: the reply is JSON that matches this schema."""
    return {"format": {"type": "json_schema", "schema": obj(**props)}}
