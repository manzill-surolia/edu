"""
The two tools of a search subagent, on the pretend library.

The agent files name Claude Code's own tools, WebSearch and WebFetch. This program has no web, so the same two names
lead to search_web and fetch_document here. "Nothing matched" is an answer; a wrong call comes back as an error.
"""

from __future__ import annotations

import json

from backend import library


def obj(**fields: dict) -> dict:
    """A JSON schema for an object with exactly these fields."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def string(description: str) -> dict:
    return {"type": "string", "description": description}


def tool(name: str, description: str, /, **fields: dict) -> dict:
    """A tool definition for the Messages API. strict: the input always matches the schema."""
    return {"name": name, "description": description, "strict": True, "input_schema": obj(**fields)}


FOR = {  # the name in the agent file -> the tool in this program
    "WebSearch": tool("search_web",
                      "Search the library by keywords. Returns up to 4 sources: id, title, publisher, date. An empty list means "
                      "that nothing matched. Open a source with fetch_document before you report it.",
                      query=string("2-6 keywords, for example 'insurance claims payments'")),
    "WebFetch": tool("fetch_document", "Open one source from the search results and read its text.",
                     source_id=string("For example S-01")),
}


def call_tool(name: str, args: dict) -> tuple[dict, bool]:
    """Run one tool. Returns the result and whether it failed."""
    value = next((v for v in (args or {}).values() if isinstance(v, str) and v.strip()), None)
    if value is None:
        return {"error": f"{name} needs its one argument, as text"}, True
    try:
        if name == "search_web":
            return {"results": library.search(value)}, False
        if name == "fetch_document":
            return library.document(value.strip()), False
        return {"error": f"no tool called {name}"}, True
    except LookupError as problem:
        return {"error": str(problem)}, True


def as_result(block, data: dict, failed: bool) -> dict:
    content = json.dumps(data, ensure_ascii=False)
    return {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": failed}
