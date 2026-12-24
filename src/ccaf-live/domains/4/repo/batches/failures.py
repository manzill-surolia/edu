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


def instead(custom_id: str, params: dict, got: Answer, document: str) -> tuple[str, dict[str, dict]]:
    """(what is done about it, the requests to send). No requests: another try can't help, a person takes the document."""
    # Step 5: Resubmit only failed documents (identified by custom_id) with appropriate modifications.
    #
    #   The same request again helps only if nothing was wrong with it, like a server that was busy. A document that exceeded the context limit stays too long, and a wrong record stays wrong, unless something changes: chunking documents that exceeded context limits, or sending the exact error back.
    #
    #   Good practice: resend only the failed requests, each with a fix for its cause: split a document that was too long, or send the exact error back.
    #   Bad practice: resending a failed request unchanged: it works for a busy server, but a too-long document or a wrong record fails the same way again.
    #
    #   So the cause of each failure picks its repair, and a cause that no other try can repair goes to a person: instead(custom_id, params, got, document) returns what to send.
    # A wrong record gets its exact error: Conversation(None, params) needs no client, because the conversation goes on in the next batch.
    if got.record:
        talk = Conversation(None, params)
        talk.add("assistant", got.message.content)
        talk.send_back(read_call(got.message)[0], got.found)
        return "the exact error", {custom_id: talk.request}
    # Nothing was wrong with the request itself (SAME_AGAIN: expired, overloaded, a timeout ...), so the same one goes again.
    if got.why in SAME_AGAIN:
        return "the same again", {custom_id: params}
    # Too long for one request: page_requests(document) makes one request per page; a page isn't cut again.
    if got.why in MAYBE_TOO_LONG and custom_id == document and (pages := page_requests(document)):
        return f"{len(pages)} pages", pages
    # Cut off by max_tokens: the same request with MORE_ROOM (64,000 tokens) for the answer.
    if got.why == "max_tokens" and params["max_tokens"] < MORE_ROOM:
        return "more room", {custom_id: params | {"max_tokens": MORE_ROOM}}
    # Words instead of a tool call: ASK_AGAIN goes behind the conversation; anything else goes to a person.
    if got.why == "no tool call":
        talk = Conversation(None, params)
        talk.add("user", ASK_AGAIN)
        return "ask for the call", {custom_id: talk.request}
    return "a person", {}
