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


class Answer(NamedTuple):
    record: dict | None = None
    found: list[Found] = []  # what is wrong with the record
    why: str = ""  # why there is none
    detail: str = ""  # the API's own words, for the person who looks into it
    message: object = None  # the whole reply, to go on from it


def read_result(result, check: Callable[[dict], list[Found]]) -> Answer:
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

# We define instead(): it returns what is done about a failed result and the requests to send (-> tuple); no requests means another try can't help, so a person takes the document.
def instead(custom_id: str, params: dict, got: Answer, document: str) -> tuple[str, dict[str, dict]]:
    # Step 5:

    # If a record came but the check found errors in it, the exact error goes back in the same conversation.
    if got.record:
        # We start a Conversation from the request that was sent (params); no client, because it only builds the next request.
        talk = Conversation(None, params)

        # We add the model's reply (got.message.content) as the "assistant" message, at the end of the messages.
        talk.add("assistant", got.message.content)

        # send_back() adds the errors (got.found) as an is_error tool_result for the call that read_call() finds in the reply.
        talk.send_back(read_call(got.message)[0], got.found)

        # We return the words for the log and the grown request (talk.request), under the same custom_id.
        return "the exact error", {custom_id: talk.request}

    # Nothing was wrong with the request itself (SAME_AGAIN: expired, overloaded, a timeout ...), so the same one goes again.
    if got.why in SAME_AGAIN:
        return "the same again", {custom_id: params}

    # Too long for one request: page_requests(document) makes one request per page (`:=` keeps them in `pages`); a page isn't cut again.
    if got.why in MAYBE_TOO_LONG and custom_id == document and (pages := page_requests(document)):
        return f"{len(pages)} pages", pages

    # Cut off by max_tokens, with less than MORE_ROOM: the same request with MORE_ROOM (64,000 tokens) for the answer (`a | b` merges two dicts).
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
