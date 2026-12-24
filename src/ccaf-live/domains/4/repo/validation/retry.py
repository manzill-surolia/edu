"""
The retry: one conversation per document; the error is the call's result.

checked_record() asks for a record, checks it, and asks once more
when the check found something.
  - The second request has the document, the failed record and the
    exact error, because the conversation goes on.
  - What is still wrong is in `left`, and a person takes it.
  - The check is an argument: passes.py uses this loop too.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from examples.request import NoRecord
from extraction.request import ASK_AGAIN, SAME_AGAIN, read_call
from validation.checks import Found

MAX_RETRIES = 1  # a second look finds a misread value. If the exact error didn't help, a person is quicker than a third one
NOT_FILED = """This record failed our checks, so it was not filed:
{errors}

Read the document again, correct what was misread, and call the tool once more with the whole record. Every value must be in
the document, and one that it doesn't have is null. Never change a value only to end an error."""
KEEP_BOTH = """
If the document really disagrees with itself, keep what it says, set conflict_detected to true and list the values."""


class Checked(NamedTuple):
    record: dict
    first: dict  # the record of the first answer, before any error went back
    found: list[Found]  # what was wrong with the first answer
    left: list[Found]  # what is still wrong, after the retry
    asked: int  # how many requests it took


class Conversation:
    """Everything that is said about one document. It only grows at its end: system, tools and the earlier messages stay
    as they were, because new models answer a changed beginning with a 400 error."""

    def __init__(self, client, request: dict):
        self.client, self.request, self.asked = client, request, 0

    def add(self, role: str, content: object) -> None:
        self.request = self.request | {"messages": [*self.request["messages"], {"role": role, "content": content}]}

    def next_call(self):
        """Claude's next tool call. Words instead of a call are answered once with a request for the call."""
        why = ""
        for last in (False, True):
            response = self.client.messages.create(**self.request)
            self.asked += 1
            call, why = read_call(response)
            if call:
                self.add("assistant", response.content)  # as it came, with everything that is in it
                return call
            if last or why in SAME_AGAIN:
                break
            self.add("user", ASK_AGAIN)
        raise NoRecord(why)

    def send_back(self, call, found: list[Found]) -> None:
        # Step 4: Send follow-up requests that include the original document, the failed extraction, and specific validation errors.
        #
        #   "Something is wrong" leaves Claude to guess again. Specific validation errors guide the model toward correction: "invoice_date and due_date can't both be right: written 2026-04-03, due 2026-03-18" says which field to read again.
        #
        #   Good practice: retry in the same conversation: keep the document and Claude's failed answer, and return the exact errors as an is_error tool_result for that call.
        #   Bad practice: starting a new request that says "something is wrong": Claude has neither its old answer nor the error, so it guesses again.
        #
        #   So the conversation goes on: the document and Claude's failed record stay in it, and the exact errors are appended as the result of that call: Conversation.send_back(call, found) adds them.
        # Each Found's says sentence names the field and what is wrong with it, and becomes one line of the list.
        errors = "\n".join(f"- {f.says}" for f in found)
        # NOT_FILED asks for the whole record again, never a value changed only to end an error; KEEP_BOTH is added when the tool has conflict_detected.
        words = NOT_FILED.format(errors=errors) + (KEEP_BOTH if "conflict_detected" in call.input else "")
        # The error goes back as an is_error tool_result for call.id, at the end of the messages, and check() runs on the next record again.
        self.add("user", [{"type": "tool_result", "tool_use_id": call.id, "is_error": True, "content": words}])


def checked_record(client, request: dict, check: Callable[[dict], list[Found]]) -> Checked:
    """The checked record of one document. Raises NoRecord when Claude gives none at all."""
    talk = Conversation(client, request)
    call = talk.next_call()
    first, found = call.input, check(call.input)
    record, left = first, found
    for _ in range(MAX_RETRIES):
        if not left or record.get("conflict_detected"):  # Claude has seen the conflict itself: a second look adds nothing
            break
        talk.send_back(call, left)
        try:
            call = talk.next_call()
        except NoRecord:  # cut off or refused: a person gets the record as it is, with its errors
            break
        record, left = call.input, check(call.input)
    return Checked(record, first, found, left, talk.asked)
