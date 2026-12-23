"""
The research material and the two tools that read it. Everything here is invented: the organisations, the
numbers and the addresses. With --live, real Claude searches these same pages, not the web.
"""

from __future__ import annotations

WEB = [
    {"source": "https://example.org/studies/hybrid-trial", "title": "Northfield Institute hybrid work trial",
     "published": "2025-03-10",
     "text": "In a randomised trial of 900 staff, those working two days a week at home resigned 28% less often. "
             "Their performance ratings did not change."},
    {"source": "https://example.com/reports/remote-output", "title": "Larkspur Economics report on fully remote output",
     "published": "2024-11-18",
     "text": "Support agents who moved from the office to fully remote work closed 9% more tickets per hour than before "
             "the move. All 600 agents had volunteered."},
    {"source": "https://example.org/data/service-desk-panel", "title": "Veldt University panel on fully remote output",
     "published": "2025-06-02",
     "text": "Across 40 service desks, fully remote agents closed 6% fewer tickets per hour than office agents. "
             "Agents were assigned to a location by their employer."},
]
DOCUMENTS = [
    {"source": "council-staff-survey.pdf", "title": "Harbour City Council staff survey", "published": "2025-01-20",
     "text": "71% of staff said they would look for another job if home working ended. Staff who worked at home at least "
             "two days a week resigned 25% less often than office staff."},
    {"source": "mentoring-review.pdf", "title": "Fenwick Group mentoring review", "published": "2024-09-05",
     "text": "New starters in fully remote teams received 20% less written feedback in their first six months than new "
             "starters in office teams."},
]
BY_SOURCE = {item["source"]: item for item in WEB + DOCUMENTS}


def search_web(query: str) -> list[dict]:
    """Pages that share at least two words with the query, best match first. No match is an empty list, not an error."""
    words = {w.strip(".,?\"'").lower() for w in query.split()}
    scored = [(len(words & set(f"{p['title']} {p['text']}".lower().replace(".", "").split())), p) for p in WEB]
    return [p for score, p in sorted(scored, key=lambda pair: -pair[0]) if score >= 2]


def read_document(name: str) -> list[dict]:
    """One document as a list, so both tools return the same shape."""
    found = [d for d in DOCUMENTS if d["source"] == name]
    if not found:
        raise LookupError(f"No document {name!r}. Available: " + ", ".join(d["source"] for d in DOCUMENTS))
    return found


def define(name: str, description: str, prop: str, meaning: str) -> dict:
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": {prop: {"type": "string", "description": meaning}},
                             "required": [prop], "additionalProperties": False}}


TOOLS = {
    "search_web": define(
        "search_web", "Search public web pages about working from home. Returns each page's address (source), title, "
        "publication date and text; an empty list means nothing matched. Not for internal files: use read_document.",
        "query", "Three to six plain words, for example: hybrid trial staff resigned"),
    "read_document": define(
        "read_document", "Read one internal document by file name. Returns its name (source), title, publication date and "
        "text. Available: " + ", ".join(d["source"] for d in DOCUMENTS) + ". Not for web pages: use search_web.",
        "name", "The file name, for example mentoring-review.pdf"),
}
FUNCS = {"search_web": search_web, "read_document": read_document}


def run_tool(name: str, args: dict) -> list[dict]:
    return FUNCS[name](**args)
