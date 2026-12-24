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


@dataclass(frozen=True)
class Try:
    """What became of one request in one batch."""
    code: str = ""  # the test file, when it is good
    cause: str = ""  # why there is none
    detail: str = ""  # for the person who has to look


# We define judge(): it says what became of one entry's result, as a Try (-> Try); `tokens` counts the input of its request and is called only when needed.
def judge(result, tokens: Callable[[], int | None], window: int) -> Try:
    # A request that ran ("succeeded") still has to give a whole answer with tests in it.
    if result.type == "succeeded":
        # read_tests() gives the test file and "", or "" and why there is none (a stop_reason such as max_tokens, or what is wrong with the answer).
        code, why = read_tests(result.message)

        # We return a Try with the code; STOPPED.get(why, why) turns max_tokens into CUT_OFF and model_context_window_exceeded into TOO_LONG, and keeps any other reason as it is.
        return Try(code, STOPPED.get(why, why))

    # A result that is neither succeeded nor errored is expired or canceled: that word is the cause.
    if result.type != "errored":
        return Try(cause=result.type)

    # The error itself sits in result.error.error, with its type and message.
    error = result.error.error

    # An error of the server side (one of SERVER_ERRORS, such as overloaded_error) gets the cause SERVER_ERROR, with its type as the detail.
    if error.type in SERVER_ERRORS:
        return Try(cause=SERVER_ERROR, detail=error.type)

    # Any other error but invalid_request_error keeps its own type as the cause and its message as the detail.
    if error.type != "invalid_request_error":
        return Try(cause=error.type, detail=error.message)

    #   Good practice: Count the input tokens (count_tokens) to tell a request too long for the context window from a broken one: both come back as invalid_request_error.

    #   Bad practice: Searching the error message for words like "too long" breaks when the wording changes, and a broken request gets chunked for nothing.

    # Step 3:

    # tokens() counts the request's input tokens with count_tokens, or gives None when the API won't even count it.
    count = tokens()

    # count_tokens is an estimate, so an input over NEARLY (95%) of the window counts as too long already (`:,` writes the numbers with commas).
    if count is not None and count > window * NEARLY:
        return Try(cause=TOO_LONG, detail=f"{count:,} tokens, the window holds {window:,}")

    # Short enough, and still invalid: something in the request is wrong, so the cause is INVALID and the message says what.
    return Try(cause=INVALID, detail=error.message)
