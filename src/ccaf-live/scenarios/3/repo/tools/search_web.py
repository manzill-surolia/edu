"""
search_web: "nothing matched" is an answer; "no answer" is an error.

The tool of the web-search subagent, the one that searches the web.
The error carries details the coordinator can act on.
"""

from __future__ import annotations

from tools.errors import SearchLog
from tools.schema import tool

# What Claude sees of search_web: its name, when to use it, and its one input, query.
# TOOLBOX in tools/scoped.py pairs it with search_web(query); TOOLS_FOR gives it to web-search only.
# In Claude Code, tools/mcp_server.py serves it as mcp__research__search_web (started by .mcp.json).
SEARCH_WEB = tool(
    "search_web",
    "Search web pages by keywords. Returns up to 3 pages with title, publisher, url, publication date and text. An "
    "empty list means the search ran and nothing matched. If the service doesn't answer you get an error instead. "
    "For a city's own PDF files use read_document.",
    query={"type": "string", "description": "2-6 keywords, e.g. 'reflective roofs indoor temperature'"})


def search_web(query: str) -> dict:
    return SearchLog().search(query)
