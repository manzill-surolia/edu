"""
One search: name a failure where it happens, keep what has arrived.

run_search() always returns a Search. It holds:
  - the years that were answered, and the documents;
  - a structured error when something went wrong.
The error's format: .claude/schemas/structured_error.json.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema

from backend import sources

LIMIT = 30  # seconds for one search
TRIES = 2  # most short failures pass, so the search tries again itself before it reports one
SCHEMA = json.loads((Path(__file__).resolve().parents[1] / ".claude" / "schemas" / "structured_error.json").read_text("utf-8"))
KINDS = (  # the failure in Python, its error_type, and can the same source still answer?
    (TimeoutError, "timeout", True),
    (PermissionError, "access_denied", False),
    (FileNotFoundError, "not_found", False),
    (OSError, "service_unavailable", True),  # any other trouble with the connection
)
WHERE = {  # one search, as the subagent and the coordinator write it
    "source": {"type": "string", "enum": list(sources.SOURCES)},
    "first_year": {"type": "integer", "description": f"From {sources.YEARS[0]}"},
    "last_year": {"type": "integer", "description": f"To {sources.YEARS[-1]}. The same as first_year for one year"},
}
SEARCH_TOOL = {
    "name": "search_documents",
    "description": "Read all documents of your section from one source, for a range of years. "
                   + " ".join(f"{name}: {about}." for name, about in sources.SOURCES.items())
                   + " An empty list means that the search worked and nothing was published. If something fails, you get an "
                     "error with the documents that arrived and the years that were not reached.",
    "strict": True,  # the input always matches the schema
    "input_schema": {"type": "object", "properties": WHERE, "required": list(WHERE), "additionalProperties": False},
}


def quiet(line: str) -> None:
    """The default log: say nothing."""


def spans(years) -> str:
    """[2020, 2021, 2023] -> "2020-2021, 2023"."""
    parts: list[list[int]] = []
    for year in sorted(years):
        if parts and year == parts[-1][-1] + 1:
            parts[-1].append(year)
        else:
            parts.append([year])
    return ", ".join(str(p[0]) if len(p) == 1 else f"{p[0]}-{p[-1]}" for p in parts)


@dataclass
class Search:
    """One search: what was asked, what arrived, and what went wrong."""
    section: str
    source: str
    years: list[int]
    reached: list[int] = field(default_factory=list)  # the years the source answered, with or without a document
    documents: list[dict] = field(default_factory=list)
    error: dict | None = None

    @property
    def missing(self) -> list[int]:
        return [year for year in self.years if year not in self.reached]

    def __str__(self) -> str:
        return f"{self.source} {spans(self.years)}"


def structured_error(error_type: str, description: str, search: Search, *, retryable: bool, suggestions=(), asked="") -> dict:
    """An error in the one format. A bare "unavailable" doesn't fit the schema, so it can't leave this function."""
    kept = [{"document_name": d["title"], "published": d["published"], "source_url": d["url"]} for d in search.documents]
    error = {
        "isError": True, "error_type": error_type, "failure_description": description,
        "attempted_query": asked or f"{search.section} in the {search.source}, {spans(search.years)}",
        "partial_results": kept, "years_not_reached": search.missing,
        "is_retryable": retryable, "retry_suggestions": list(suggestions),
        "estimated_impact": {0: "low", 1: "low", 2: "medium"}.get(len(search.missing), "high"),
    }
    jsonschema.validate(error, SCHEMA)
    return error


def fetch(search: Search) -> None:
    """Read the source year by year. After a timeout, try once more from the year where it stopped."""
    for tries_left in reversed(range(TRIES)):
        seconds = 0
        try:
            for year, took, documents in sources.read(search.source, search.section, search.missing):
                seconds += took
                if seconds > LIMIT:
                    raise TimeoutError(f"the {search.source} had not finished {year} after {LIMIT} seconds, tried {TRIES} times")
                search.reached.append(year)
                search.documents += documents
            return
        except TimeoutError:
            if not tries_left:
                raise


def run_search(section: str, source: str, years: list[int], log=quiet) -> Search:
    search = Search(section, source, years)
    try:
        fetch(search)
    except OSError as failure:
        # Step 2: Define Error Response Schema and fill it in here, where the failure happens and its reason is known.
        #
        #   When the register stops after 2020 and 2021 of guidance, only this search knows that it was a timeout, that 2 documents had arrived and that 2022-2024 were not reached; a later step sees only what it is told.
        #
        #   Good practice: build the error where the failure happens, with its type, what was tried, the partial results and what to try next, so the coordinator can choose well.
        #   Bad practice: passing on a bare "search failed": the coordinator can't tell a timeout worth retrying from an expired key, and the documents that did arrive are lost.
        #
        #   The fix turns the failure into one structured error, .claude/schemas/structured_error.json: its type, what was attempted, the documents that did arrive, the missing years and what to try next: run_search(section, source, years, log).
        # KINDS gives the failure's error_type and whether the same source could still answer: after a timeout yes, with an expired key no.
        kind, retryable = next((k, again) for error, k, again in KINDS if isinstance(failure, error))
        # A short failure text such as "reset" says too little, so it becomes "the register did not answer: reset".
        what = f"the {source} did not answer: {failure or type(failure).__name__}"
        # structured_error(kind, description, search, ...) keeps the documents that arrived and checks the schema; ways_on(search, kind, retryable) adds what to try next.
        search.error = structured_error(kind, what if len(str(failure)) < 20 else str(failure), search, retryable=retryable,
                                        suggestions=ways_on(search, kind, retryable))
        log(f"[2] {section}, {search}: {kind}, {len(search.documents)} kept")
        return search
    # Step 4: Report an Empty Result (not an error) once every year has answered: no documents is a true result.
    #
    #   The register has no documents on payments, so the search of 2020-2024 answers every year with nothing; that is one of the valid empty results, an answer that must never look like a failure, nor a failure like it.
    #
    #   Good practice: report "searched, nothing found" as a success with an empty list, kept apart from errors, so Claude can trust a real empty answer and retry only failures.
    #   Bad practice: treating an empty result as an error: Claude retries a search that already answered, and spends turns on a source that has nothing to give.
    #
    #   The fix returns the Search without an error, so the hand-over says isError false with an empty list: run_search(section, source, years, log) returns it.
    # Only a search whose every year answered gets here: fetch(search) put each year in search.reached, with or without documents.
    log(f"[4] {section}, {search}: answered, {len(search.documents)} documents")
    # search.error stays None, so HandOver.as_result() hands over isError false and the documents, here none.
    return search


def ways_on(search: Search, kind: str, retryable: bool) -> list[str]:
    """What the coordinator could do next. Suggestions only: it decides."""
    others = ", ".join(name for name in sources.SOURCES if name != search.source)
    ways = [f"Ask another source, if it was not asked yet: {others}"]
    if retryable and len(search.missing) > 1:
        ways.insert(0, f"Ask the {search.source} again, for fewer years than {spans(search.missing)}")
    if kind == "access_denied":
        ways.append("Ask a person for a new key")
    if search.documents:
        ways.append(f"Go on with {len(search.documents)} documents and name the gap")
    return ways


def read_where(args: object) -> tuple[str, list[int]]:
    """(source, years) from a tool call. Raises ValueError with words that Claude can act on."""
    args = args if isinstance(args, dict) else {}
    source, first, last = (args.get(name) for name in WHERE)
    if not isinstance(source, str) or source not in sources.SOURCES:
        raise ValueError(f"source must be one of: {', '.join(sources.SOURCES)}")
    if first not in sources.YEARS or last not in sources.YEARS or first > last:
        raise ValueError(f"first_year and last_year must be years from {sources.YEARS[0]} to {sources.YEARS[-1]}, in this order")
    return source, [year for year in sources.YEARS if first <= year <= last]


def call_tool(section: str, name: str, args: object, log=quiet) -> tuple[Search | None, dict]:
    """Run one call of a subagent. Returns the search, or None when the call was wrong, and the result for Claude."""
    try:
        if name != SEARCH_TOOL["name"]:
            raise ValueError(f"no tool called {name}")
        source, years = read_where(args)
    except ValueError as problem:  # nothing was searched: the subagent corrects its call
        return None, structured_error("invalid_input", f"The call was wrong: {problem}", Search(section, "", []), retryable=False,
                                      suggestions=["Correct the call"], asked=f"{name} {json.dumps(args)}")
    search = run_search(section, source, years, log)
    return search, {**(search.error or {"isError": False}), "documents": search.documents}
