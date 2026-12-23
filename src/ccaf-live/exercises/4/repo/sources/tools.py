"""
The two research tools as Claude sees them. Each description also says what the tool
is not for, so the two are not mixed up. Which subagent gets which tool is decided
in subagents/.
"""

from __future__ import annotations

from sources.library import DOCUMENTS, read_document, search_web


def define(name: str, description: str, prop: str, meaning: str) -> dict:
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": {prop: {"type": "string", "description": meaning}},
                             "required": [prop], "additionalProperties": False}}


TOOLS = {
    "search_web": define(
        "search_web", "Search public web pages about working from home. Returns each page's address (source), "
        "title, publication date and text; an empty list means nothing matched. Not for internal files: use "
        "read_document.",
        "query", "Three to six plain words, for example: hybrid trial staff resigned"),
    "read_document": define(
        "read_document", "Read one internal document by file name. Returns its name (source), title, publication "
        "date and text. Available: " + ", ".join(d["source"] for d in DOCUMENTS)
        + ". Not for web pages: use search_web.",
        "name", "The file name, for example mentoring-review.pdf"),
}
FUNCTIONS = {"search_web": search_web, "read_document": read_document}


def run_tool(name: str, args: dict) -> list[dict]:
    return FUNCTIONS[name](**args)
