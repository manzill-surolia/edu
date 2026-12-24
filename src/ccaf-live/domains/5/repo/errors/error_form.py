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
    #
    #   When a tool comes back with nothing, there are two very different stories behind it. If the call timed out, the source never answered, so we still know nothing and a retry may be worthwhile. That is an access failure. If the search ran and matched zero records, the source did answer, and its answer was "none". That is a valid empty result, and retrying it would be pointless.
    #
    #   Good practice: make your tool tell "the source did not answer" apart from "it answered: nothing found", because Claude can only report what the tool result says.
    #   Bad practice: returning an empty list on a timeout: Claude then reports "no results" for a source that never answered, and nobody tries again.
    #
    #   The two are easiest to tell apart at the moment the call returns, so that is where we read each reply: after_tool(name, args, raw, attempts, partial_results) receives the raw reply.
    if isinstance(raw, TimeoutError):
        # A timeout means the source never answered: an access failure, worth a retry.
        problem = ("transient", str(raw))
    else:
        # Any other reply goes to the reader for that tool, READERS[name](raw).
        problem = READERS[name](raw)
    if problem is None:
        # The reader found no error: the source answered, even if the answer is empty, so the result goes on as ok(data).
        return ok(raw["hits"] if name == "search_rates" else raw)
    # It returned an error category instead, so we wrap it as fail(error(category, tool, args, raw_error, ...)).
    # That structured error context always carries the same fields, so whatever handles it next can see what failed, what was tried, and whether to try again.
    chapters = raw.get("chapters") if problem[0] == "context_exceeded" else None
    return fail(json.dumps(error(problem[0], name, args, problem[1], attempts, partial_results, chapters)))
