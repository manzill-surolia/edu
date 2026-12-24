"""
The code behind the tools search_codebase, grep_files, find_references.

The same code runs whichever descriptions Claude has read.
  - Every result has one shape: the count, then file and line of each.
  - A wrong pick is no error here: grep_files answers a question
    about uses too, with more lines.
"""

from __future__ import annotations

import json
import re

from mcp_server.code_index import ROOT, CodeIndex, text_files
from mcp_server.tool_descriptions import DEFINED, FIELD, TEXT

MOST = 50  # matches sent back: one careless pattern must not fill the conversation


def grep(pattern: str, root=ROOT) -> list[dict]:
    """Every line of every file that matches the pattern. It sees letters, so a comment counts like code."""
    try:
        wanted = re.compile(pattern)
    except re.error as problem:
        raise ValueError(f"{pattern!r} is not a valid regular expression ({problem}). "
                         "Put \\ before special characters.") from None
    found = []
    # Go through every file text_files(root) reads, and its lines numbered from 1; keep each line wanted.search() finds.
    for file, text in text_files(root).items():
        for number, line in enumerate(text.splitlines(), 1):
            if wanted.search(line):
                found.append({"file": file, "line": number, "text": line.strip()})
    return found


def ok(matches: list[dict]) -> dict:
    data = {"total": len(matches), "matches": matches[:MOST]}
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(message: str) -> dict:
    return {"content": [{"type": "text", "text": json.dumps({"error": message})}], "isError": True}


def call_tool(name: str, args: dict, root=ROOT) -> dict:
    """Run one tool. Always returns {"content": [...], "isError": bool}; a failure is a result too."""
    if name not in FIELD:
        return fail(f"no tool called {name}")
    value = (args or {}).get(FIELD[name])
    if not isinstance(value, str) or not value.strip():
        return fail(f"{name} needs {FIELD[name]}: a text that is not empty")
    try:
        if name == TEXT:
            return ok(grep(value, root))
        index = CodeIndex(root)  # read again for every call, so an edited file counts at once
        return ok(list(index.find(value.strip()).values()) if name == DEFINED else index.references(value.strip()))
    except (LookupError, ValueError, SyntaxError) as problem:
        return fail(str(problem))


def matches_in(result: dict) -> list[dict]:
    """The matches a tool result carries back to Claude. An error carries none."""
    return json.loads(result["content"][0]["text"]).get("matches", [])
