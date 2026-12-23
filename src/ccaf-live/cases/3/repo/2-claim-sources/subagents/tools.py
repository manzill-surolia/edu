"""
The one tool of each research subagent, on the pretend library. Synthesis has none.

A result carries the source's url, title, publisher and date next to its text. That is where a finding's source comes
from. "Nothing matched" is an answer; a wrong call comes back as an error.
"""

from __future__ import annotations

import json

from backend import library


def tool(name: str, description: str, argument: str, about: str) -> dict:
    """A tool with one text argument, for the Messages API. strict: the input always matches the schema."""
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": {argument: {"type": "string", "description": about}},
                             "required": [argument], "additionalProperties": False}}


FOUND = "Returns each match with its url, title, publisher, publication date (null if it has none) and text. "
TOOLS = {  # subagent -> its tools
    "web-search": [tool("search_web", f"Search the web by keywords. {FOUND}An empty list means that nothing matched.",
                        "query", "1-6 keywords, for example 'blockchain trial enrollment'")],
    "document-analysis": [tool("read_document", f"Read one document by its file name. {FOUND}",
                               "name", "As your prompt gives it, for example report-2022.pdf")],
    "clinical-research": [tool("search_studies", f"Search medical studies and regulators' texts by keywords. {FOUND}"
                               "An empty list means that nothing matched.",
                               "query", "1-6 keywords, for example 'blockchain trial consent'")],
}


def call_tool(name: str, args: object) -> tuple[list[dict], str]:
    """Run one tool. Returns the sources it found, and an error text when the call failed."""
    value = next((v for v in args.values() if isinstance(v, str) and v.strip()), None) if isinstance(args, dict) else None
    if value is None:
        return [], f"{name} needs its one argument, as text"
    try:
        if name == "search_web":
            return library.search(library.WEB, value), ""
        if name == "search_studies":
            return library.search(library.STUDIES, value), ""
        if name == "read_document":
            return [library.document(value)], ""
        return [], f"no tool called {name}"
    except LookupError as problem:
        return [], str(problem)


def as_result(block, found: list[dict], error: str) -> dict:
    content = json.dumps({"error": error} if error else {"sources": found}, ensure_ascii=False)
    return {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": bool(error)}
