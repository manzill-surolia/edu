"""
The research material and the two ways to read it. Everything in web_pages.json and
documents.json is invented: the organisations, the numbers and the addresses. With
--live, real Claude searches these same pages, not the web.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB_PAGES = json.loads((HERE / "web_pages.json").read_text(encoding="utf-8"))
DOCUMENTS = json.loads((HERE / "documents.json").read_text(encoding="utf-8"))
BY_SOURCE = {item["source"]: item for item in WEB_PAGES + DOCUMENTS}  # address or file name -> the page itself


def search_web(query: str) -> list[dict]:
    """Pages that share at least two words with the query, best match first. No match: an empty list, not an error."""
    words = {w.strip(".,?\"'").lower() for w in query.split()}

    def score(page: dict) -> int:
        return len(words & set(f"{page['title']} {page['text']}".lower().replace(".", "").split()))

    return [p for p in sorted(WEB_PAGES, key=score, reverse=True) if score(p) >= 2]


def read_document(name: str) -> list[dict]:
    """One document as a list, so both tools return the same shape."""
    found = [d for d in DOCUMENTS if d["source"] == name]
    if not found:
        raise LookupError(f"No document {name!r}. Available: " + ", ".join(d["source"] for d in DOCUMENTS))
    return found
