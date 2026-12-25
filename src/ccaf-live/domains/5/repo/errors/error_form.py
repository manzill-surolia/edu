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


#   Good practice: make your tool tell "the source did not answer" apart from "it answered: nothing found", because the model can only report what the tool result says.

#   Bad practice: returning an empty list on a timeout: the model then reports "no results" for a source that never answered, and nobody tries again.

# after_tool(): decides what the model gets from one call to a source.
#   def after_tool(...)  makes a function with this name
#   name: str            input: the tool's name, "search_rates"
#   args: dict           input: its input, {"query": "savings account"}
#   raw                  input: the source's reply, or a TimeoutError
#   attempts: int = 1    input: how often the call was made; 1 if not given
#   partial_results=()   input: what the subagent has so far; () is empty
#   -> dict              returns a tool result: the data, or the error
def after_tool(name: str, args: dict, raw, attempts: int = 1, partial_results=()) -> dict:
    # Step 2:

    # isinstance() checks whether the source's reply is a TimeoutError.
    if isinstance(raw, TimeoutError):
        # A timeout means the source never answered: an access failure, worth a retry, so the category is "transient".
        #   ("transient", ...)  a pair: the category comes first
        #   str(raw)            its words: "no answer within 30 seconds"
        problem = ("transient", str(raw))
    else:
        # Any other reply goes to the reader for that tool, which knows how its source says "no".
        #   READERS[name]  finds the reader by the tool's name: from_portal
        #   (raw)          calls it with the source's reply
        #   problem        None, or a pair: ("validation", "HTTP 400, ...")
        problem = READERS[name](raw)

    # If the reader found no error (None), the source answered, even if the answer is empty.
    if problem is None:
        # So the data goes on as a result: an empty list is a valid answer, and no error.
        #   A if ... else B  A for the tool search_rates, B for the others
        #   raw["hits"]      the portal's list of offers; [] for none
        #   raw              the whole reply of the library or the register
        #   ok(...)          wraps the data as a tool result, no error
        return ok(raw["hits"] if name == "search_rates" else raw)

    # The study's chapters, only when the text was too long: the alternative can name them then.
    #   problem[0]           the first of the pair: the category
    #   raw.get("chapters")  the chapters in the reply: {"1": "Method", ...}
    #   A if ... else None   A for context_exceeded, None for other errors
    chapters = raw.get("chapters") if problem[0] == "context_exceeded" else None

    # The error goes on in the one form: the same fields every time, so whoever handles it sees what failed and what was tried.
    #   error(...)       builds the form, a dict with always the same fields
    #   problem[0]       the category: "transient"
    #   name, args       what was attempted: the tool and its input
    #   problem[1]       the source's words: "HTTP 503, service unavailable"
    #   attempts         how often the call was made
    #   partial_results  what the subagent has so far
    #   chapters         the study's chapters, or None
    #   json.dumps(...)  writes the form as JSON text
    #   fail(...)        wraps the text as a tool result that is an error
    return fail(json.dumps(error(problem[0], name, args, problem[1], attempts, partial_results, chapters)))
