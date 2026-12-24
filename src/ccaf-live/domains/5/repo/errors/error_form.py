"""One form for every error, before Claude reads it.

after_tool() stands behind every call to a source.
  - Each source has its own reader, which knows how it says "no".
  - CATEGORIES is the one list of what a category means:
    the code and the coordinator's prompt both use it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from tools.bank_tools import fail, ok


@dataclass(frozen=True)
class Category:
    is_retryable: bool  # can the very same call work a little later?
    needs_person: bool  # nobody in the team can solve it
    alternative: str  # what can be done instead of the same call
    for_coordinator: str  # the line in the coordinator's prompt


CATEGORIES = {
    "transient": Category(True, False, "ask again later, or go on and name the gap",
                          "the call was already repeated. Go on without it."),
    "validation": Category(False, False, "correct the input as raw_error says, and call again",
                           "the input was wrong. Start the subagent again with a task that avoids it."),
    "context_exceeded": Category(False, False, "a new subagent for single chapters",
                                 "the text is too long for one request. Start the subagent again and name in the task the "
                                 "chapters that the question needs, not all of them."),
    "permission": Category(False, True, "a person asks the owner of the source for the right to read it",
                           "a person has been told. Go on without it."),
    "unknown": Category(False, True, "a person reads what the source has said", "a person has been told. Go on without it."),
    "broken_off": Category(True, False, "start the subagent again", "the subagent stopped too early. Start it once more."),
}


def one_line(text) -> str:
    return " ".join(str(text).split())


def from_portal(raw) -> tuple[str, str] | None:
    said = raw if isinstance(raw, dict) else {}
    status = said.get("http")
    if status == 200 and isinstance(said.get("hits"), list):
        return None
    kind = {"400": "validation", "401": "permission", "403": "permission"} | dict.fromkeys(("429", "500", "502", "503", "504"), "transient")
    return kind.get(str(status), "unknown"), f"HTTP {status}, {said.get('text', 'no text')}"


def from_library(raw) -> tuple[str, str] | None:
    said = raw if isinstance(raw, dict) else {}
    if "error_code" not in said and isinstance(said.get("text"), str) and said["text"]:
        return None
    kind = {"NOT_FOUND": "validation", "REQUEST_TOO_LARGE": "context_exceeded"}
    return kind.get(str(said.get("error_code")), "unknown"), f"{said.get('error_code', 'NO CODE')}, {said.get('detail', 'no text')}"


def from_register(raw) -> tuple[str, str] | None:
    if isinstance(raw, list):
        return None
    fault = re.fullmatch(r'<fault code="([A-Z]+)-\d+">(.*)</fault>', str(raw), re.DOTALL)
    kind = {"AUTH": "permission", "TABLE": "validation"}
    return (kind.get(fault[1], "unknown"), fault[2]) if fault else ("unknown", str(raw))


READERS = {"search_rates": from_portal, "read_document": from_library, "read_register": from_register}


def error(category: str, tool: str, args: dict, raw_error: str, attempts: int = 1, partial_results=(), chapters=None) -> dict:
    """The one form. Every field is always there, so nobody has to guess what a missing one means."""
    instead = CATEGORIES[category].alternative
    if chapters:
        instead += ": " + ", ".join(f"{number} {title}" for number, title in chapters.items())
    return {"category": category, "is_retryable": CATEGORIES[category].is_retryable, "attempted": {"tool": tool, **args},
            "attempts": attempts, "raw_error": one_line(raw_error)[:200], "partial_results": [*partial_results], "alternatives": instead}


def after_tool(name: str, args: dict, raw, attempts: int = 1, partial_results=()) -> dict:
    """What Claude gets: the source's data unchanged, or its error in the one form."""
    # Step 2: Tell access failures from valid empty results.
    #   Means: a timeout is an access failure (no answer yet: retry?);
    #     zero matches is a valid empty result (the source did answer).
    #   Fix: read each reply right where the call returns, and turn an
    #     error into structured error context, with the same fields always.
    #   How: after_tool(name, args, raw, attempts, partial_results) runs
    #     READERS[name](raw). None means an answer, so ok(data); else
    #     fail(error(category, tool, args, raw_error, ...)).
    #   - A reply no reader knows becomes "unknown", never "empty".
    if isinstance(raw, TimeoutError):
        problem = ("transient", str(raw))
    else:
        problem = READERS[name](raw)
    if problem is None:
        return ok(raw["hits"] if name == "search_rates" else raw)
    chapters = raw.get("chapters") if problem[0] == "context_exceeded" else None
    return fail(json.dumps(error(problem[0], name, args, problem[1], attempts, partial_results, chapters)))
