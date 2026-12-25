"""
Why a request gave no tests, and what the next batch gets instead.

  cause                                    the next batch gets
  too long: the input is over the window   chunks of the file
  cut off: the answer ran out of room      the same request,
                                           with twice the room
  server error, or expired                 the same request again
  anything else, such as invalid, refusal  nothing: a person looks
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from recovery.request import read_tests

TOO_LONG, CUT_OFF, SERVER_ERROR, INVALID = "too long", "cut off", "server error", "invalid request"
CHUNKS, MORE_ROOM, SAME, PERSON = "chunks of the file", "the same with twice the room", "the same again", "a person"
# schema_enforcement_failed is a stop_reason: in rare cases the answer
# doesn't match the schema. Sending it again can help.
FIX = {TOO_LONG: CHUNKS, CUT_OFF: MORE_ROOM, SERVER_ERROR: SAME, "expired": SAME, "schema_enforcement_failed": SAME}

SERVER_ERRORS = ("api_error", "overloaded_error", "timeout_error", "rate_limit_error")
STOPPED = {"max_tokens": CUT_OFF, "model_context_window_exceeded": TOO_LONG}  # the answer isn't whole
NEARLY = 0.95  # count_tokens is an estimate, so a request just under the window counts as too long

# A function with no inputs that counts a request's input tokens: a number, or None when the API won't count it.
CountTokens = Callable[[], int | None]


@dataclass(frozen=True)
class Try:
    """What became of one request in one batch."""
    code: str = ""  # the test file, when it is good
    cause: str = ""  # why there is none
    detail: str = ""  # for the person who has to look


# judge(): says what became of one entry's result, and why there is no test file when there is none.
#   def judge(...)       makes a function with this name; Night.read()
#                        in recovery/night.py calls it for each result
#   result               input: the entry's result: its type, "succeeded"
#                        or "errored", and the message or the error
#   tokens: CountTokens  input: counts the input tokens of its request;
#                        called only when an error needs it
#   window: int          input: the model's context window, 4000 tokens
#                        in the pretend API
#   -> Try               returns a Try: the test file, or the cause
#                        ("too long") and a detail for a person
def judge(result, tokens: CountTokens, window: int) -> Try:
    # If the request ran (result.type is "succeeded"), it still has to give a whole answer with tests in it, so we read that answer.
    if result.type == "succeeded":
        # read_tests() gives the test file and "", or "" and why there is none (a stop_reason such as max_tokens, or what is wrong with the answer).
        code, why = read_tests(result.message)

        # We return a Try with the code and the cause in our own words, when there is one.
        #   Try(code, ...)         the test file, or "" when there is none
        #   STOPPED.get(why, why)  "max_tokens" becomes CUT_OFF ("cut off"),
        #                          model_context_window_exceeded TOO_LONG;
        #                          any other reason stays as it is
        return Try(code, STOPPED.get(why, why))

    # If the result is neither succeeded nor errored, it expired or was canceled: we return that word as the cause.
    if result.type != "errored":
        return Try(cause=result.type)

    # We take the error itself from result.error.error: it has a type and a message.
    error = result.error.error

    # If the error is on the server side (one of SERVER_ERRORS, such as overloaded_error), we return the cause SERVER_ERROR, with its type as the detail.
    if error.type in SERVER_ERRORS:
        return Try(cause=SERVER_ERROR, detail=error.type)

    # If it is any other error but invalid_request_error, we return its own type as the cause and its message as the detail.
    if error.type != "invalid_request_error":
        return Try(cause=error.type, detail=error.message)

    #   Good practice: Count the input tokens (count_tokens) to tell a request too long for the context window from a broken one: both come back as invalid_request_error.

    #   Bad practice: Searching the error message for words like "too long" breaks when the wording changes, and a broken request gets chunked for nothing.

    # Step 3:

    # We call tokens(): it counts the request's input tokens with count_tokens, or gives None when the API won't even count it.
    count = tokens()

    # If the count is over NEARLY (95%) of the window, we return TOO_LONG: count_tokens is an estimate, so a request just under the window counts as too long already.
    #   count is not None  the API could count it
    #   window * NEARLY    3800 of a 4000-token window
    #   {count:,}          the number with commas: "4,496"
    if count is not None and count > window * NEARLY:
        return Try(cause=TOO_LONG, detail=f"{count:,} tokens, the window holds {window:,}")

    # Short enough, and still invalid: something in the request is wrong, so we return the cause INVALID with the API's message.
    return Try(cause=INVALID, detail=error.message)
