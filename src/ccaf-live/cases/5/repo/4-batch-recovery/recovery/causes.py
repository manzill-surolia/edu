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


def judge(result, tokens: Callable[[], int | None], window: int) -> Try:
    """`result` is one entry's result. `tokens` counts the input of its request, and is called only when needed."""
    if result.type == "succeeded":
        code, why = read_tests(result.message)
        return Try(code, STOPPED.get(why, why))
    if result.type != "errored":
        return Try(cause=result.type)  # expired, or canceled
    error = result.error.error
    if error.type in SERVER_ERRORS:
        return Try(cause=SERVER_ERROR, detail=error.type)
    if error.type != "invalid_request_error":
        return Try(cause=error.type, detail=error.message)

    # Step 3: Categorize failures: count the tokens to tell an input that is too long from a bad request.
    #
    #   The case study counts context_length_exceeded failures, but the API has no such error type: a file too long for the window and a request with a mistake in it both come back as invalid_request_error. The window is the most tokens (pieces of words) one request may hold. In the pretend run 15 of the 20 failures have that type, 12 too long and 3 with an empty text block, and each needs another fix. The words of the message can change, so they are not searched.
    #
    #   Good practice: Count the input tokens (count_tokens) to tell a request too long for the context window from a broken one: both come back as invalid_request_error.
    #   Bad practice: Searching the error message for words like "too long" breaks when the wording changes, and a broken request gets chunked for nothing.
    #
    #   So the input tokens of the request are counted, and an input over the window is "too long", any other invalid request a mistake, in judge(result, tokens, window).
    # tokens() counts the request's input with count_tokens; None means the API won't even count it (400 or 413), so a person has to look.
    count = tokens()
    # count_tokens is an estimate, so an input over NEARLY (95%) of the window counts as too long already.
    if count is not None and count > window * NEARLY:
        return Try(cause=TOO_LONG, detail=f"{count:,} tokens, the window holds {window:,}")
    # Short enough, and still invalid: something in the request is wrong, and the message says what.
    return Try(cause=INVALID, detail=error.message)
