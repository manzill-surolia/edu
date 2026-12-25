"""
Why a request gave no usable record, and what goes out instead.

  the cause                            what goes out instead
  the server couldn't, or it expired   the same request
  too long for one request             one request for each page
  cut off by max_tokens                the same, with more room
  words instead of a tool call         the question for the call,
                                       behind it
  a record that fails the check of     the exact error, behind it
    validation/
  anything else: a request mistake,    nothing: a person takes the
    a refusal, a stopped batch         document
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from batches.pages import page_requests
from extraction.request import ASK_AGAIN, read_call
from validation.checks import Found
from validation.retry import Conversation

# Nothing was wrong with these requests, so the same one can work next time.
#   - "no_answer" is ours: a call that got none.
SAME_AGAIN = ("expired", "api_error", "overloaded_error", "timeout_error", "rate_limit_error", "schema_enforcement_failed",
              "no_answer", "no result")
# "prompt is too long" has no type of its own, and a message's words change.
#   - So code doesn't look for them.
#   - It asks what it can answer itself:
#     does this document have pages to send one by one?
MAYBE_TOO_LONG = ("invalid_request_error", "request_too_large", "model_context_window_exceeded")
MORE_ROOM = 64_000  # tokens for an answer that was cut off. The usual request has 16,000

# Names for the types below, from the inside out.
# One request: what is sent to the API for one document, or one page.
Request = dict

# Each custom_id -> its request: {"PF-9060-page1": {...}}
Requests = dict[str, Request]

# What a check found wrong with a record; an empty list when all is right.
Findings = list[Found]

# A check: a function that gets a record and returns what is wrong with it.
Check = Callable[[dict], Findings]


class Answer(NamedTuple):
    record: dict | None = None
    found: Findings = []  # what is wrong with the record
    why: str = ""  # why there is none
    detail: str = ""  # the API's own words, for the person who looks into it
    message: object = None  # the whole reply, to go on from it


def read_result(result, check: Check) -> Answer:
    """What one result really holds. "succeeded" says that Claude answered: not that there is a record, or a right one."""
    if result is None:
        return Answer(why="no result")
    if result.type == "errored":
        error = result.error.error  # result.error is the whole reply of the API, the error itself is one level down
        return Answer(why=error.type, detail=error.message)
    if result.type != "succeeded":  # expired or canceled
        return Answer(why=result.type)
    call, why = read_call(result.message)
    return Answer(call.input, check(call.input), message=result.message) if call else Answer(why=why, message=result.message)


#   Good practice: resend only the failed requests, each with a fix for its cause: split a document that was too long, or send the exact error back.

#   Bad practice: resending a failed request unchanged: it works for a busy server, but a too-long document or a wrong record fails the same way again.

# instead(): says what goes out in place of a request that gave no usable record.
#   def instead(...)         makes a function with this name
#   custom_id: str           input: the request's name, "PF-9060"
#   params: dict             input: the request as it was sent
#   got: Answer              input: what came back: a record with errors,
#                            or why there is no record
#   document: str            input: the document that the request is about
#   -> tuple[str, Requests]  returns two things: words for the log, and
#                            the requests to send. No requests: another
#                            try can't help, so a person takes it
def instead(custom_id: str, params: dict, got: Answer, document: str) -> tuple[str, Requests]:
    # Step 5:

    # If a record came but the check found errors in it, the exact error goes back in the same conversation.
    if got.record:
        # We start a Conversation from the request that was sent (params); no client, because it only builds the next request.
        talk = Conversation(None, params)

        # We add the model's reply (got.message.content) as the "assistant" message, at the end of the messages.
        talk.add("assistant", got.message.content)

        # send_back() adds the errors as an is_error tool_result for the tool call that brought the record.
        #   read_call(got.message)  gives two things: the tool call in the
        #                           reply, and why there is none ("" here)
        #   [0]                     the first of the two: the tool call
        #   got.found               the errors that the check found in it
        talk.send_back(read_call(got.message)[0], got.found)

        # We return the words for the log and the grown request (talk.request), under the same custom_id.
        return "the exact error", {custom_id: talk.request}

    # Nothing was wrong with the request itself (SAME_AGAIN: expired, overloaded, a timeout ...), so the same one goes again.
    if got.why in SAME_AGAIN:
        return "the same again", {custom_id: params}

    # Too long for one request: if the error is the kind a long document gives, and the request was the whole document, we try it page by page; a page isn't cut again.
    #   got.why in MAYBE_TOO_LONG  the kind of error a long document gives
    #   custom_id == document      the request was the whole document,
    #                              not one of its pages
    if got.why in MAYBE_TOO_LONG and custom_id == document:
        # page_requests() makes one request for each page of the document, by custom_id; a document of one page gives {}.
        pages = page_requests(document)

        # If there are pages, we return the words for the log ("3 pages", from len(pages) in an f-string) and the page requests; with none, we go on to the tests below.
        if pages:
            return f"{len(pages)} pages", pages

    # Cut off by max_tokens: the same request goes out again, with more room for the answer.
    #   got.why == "max_tokens"           the answer stopped at its limit
    #   params["max_tokens"] < MORE_ROOM  and that limit was below 64,000
    #                                     tokens, so more room can help
    #   params | {...}                    a new dict: the same request, but
    #   "max_tokens": MORE_ROOM           with 64,000 tokens for the answer
    if got.why == "max_tokens" and params["max_tokens"] < MORE_ROOM:
        return "more room", {custom_id: params | {"max_tokens": MORE_ROOM}}

    # If the model answered in words instead of a tool call, we ask for the call again at the end of the same conversation.
    if got.why == "no tool call":
        # We start a Conversation from the request that was sent (params).
        talk = Conversation(None, params)

        # We add ASK_AGAIN as a "user" message at the end: the whole answer must be one tool call.
        talk.add("user", ASK_AGAIN)

        # We return the words for the log and the grown request, under the same custom_id.
        return "ask for the call", {custom_id: talk.request}

    # Anything else (a request mistake, a refusal, a stopped batch) goes to a person: no requests.
    return "a person", {}
