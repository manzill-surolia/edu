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


# run_search(): runs one search and always returns a Search, with an error if it failed.
#   def run_search(...)  makes a function with this name; call_tool() below
#                        calls it for each search_documents call
#   section: str         input: the section, "guidance"
#   source: str          input: the source to ask, "register"
#   years: list[int]     input: the years to read, [2020, ..., 2024]
#   log=quiet            where the log goes; quiet writes it nowhere
#   -> Search            returns the search: years reached, documents, error
def run_search(section: str, source: str, years: list[int], log=quiet) -> Search:
    # We make a Search that records what was asked: the section, the source and the years.
    search = Search(section, source, years)

    # The try block runs the search; a failure jumps to except.
    try:
        # fetch() reads the source year by year into search, and tries once more after a timeout.
        fetch(search)

    # Any OSError comes here, kept in failure; the years and documents that did arrive stay in search.
    except OSError as failure:
        #   Good practice: build the error where the failure happens, with its type, what was tried, the partial results and what to try next, so the coordinator can choose well.

        #   Bad practice: passing on a bare "search failed": the coordinator can't tell a timeout worth retrying from an expired key, and the documents that did arrive are lost.

        # Step 2:

        # We go through the rows of KINDS, in their order: a Python error, its error_type, and whether the same source can still answer.
        for error_class, error_type, can_retry in KINDS:
            # If the failure is that Python error (isinstance), its row decides: we keep the row's error_type in kind.
            if isinstance(failure, error_class):
                kind = error_type

                # We keep whether the same source can still answer in retryable.
                retryable = can_retry

                # The first row that fits decides, so we stop looking (break); OSError, the last row, fits every failure.
                break

        # We write a longer text, used below when the failure's own text is too short: "the register did not answer: reset".
        #   failure or ...          the failure as its own text: "reset"
        #   type(failure).__name__  its class name; never used here: an
        #                           exception always counts as true
        what = f"the {source} did not answer: {failure or type(failure).__name__}"

        # If the failure's own text is short (under 20 characters), it says too little, so the description is what.
        if len(str(failure)) < 20:
            description = what
        else:
            # If not, the failure's own text is the description: "the register had not finished 2022 after 30 seconds...".
            description = str(failure)

        # ways_on(search, kind, retryable) lists what the coordinator could try next.
        suggestions = ways_on(search, kind, retryable)

        # structured_error() builds the error in the one format, keeps the documents that arrived and checks the schema.
        #   kind                     the error_type: "timeout"
        #   description              what went wrong, in words
        #   search                   what arrived and what is missing
        #   retryable=retryable      can the same source still answer: True
        #   suggestions=suggestions  what to try next
        search.error = structured_error(kind, description, search, retryable=retryable, suggestions=suggestions)

        # We log the section, the search, its error_type and how many documents were kept.
        log(f"[2] {section}, {search}: {kind}, {len(search.documents)} kept")

        # We return the search with its error.
        return search

    #   Good practice: report "searched, nothing found" as a success with an empty list, kept apart from errors, so the model can trust a real empty answer and retry only failures.

    #   Bad practice: treating an empty result as an error: the model retries a search that already answered, and spends turns on a source that has nothing to give.

    # Step 4:

    # We log that the source answered, and how many documents came back.
    log(f"[4] {section}, {search}: answered, {len(search.documents)} documents")

    # search.error stays None, so HandOver.as_result() hands over isError false and the documents: an empty list when nothing was published.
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
