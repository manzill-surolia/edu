"""
PostToolUse hooks that turn each system's answer into the desk's format.

A day is written YYYY-MM-DD, and a status is a word.
  - The payout register knows no time of day.
  - So the other two systems are cut to the day as well:
    adding 00:00 would make up a time nobody wrote down.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from loop.agent_loop import quiet
from tools.claim_tools import read_result


def day_from_seconds(value: int) -> str:
    return datetime.fromtimestamp(value, tz=timezone.utc).date().isoformat()


def day_from_iso(value: str) -> str:
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.tzinfo is None:
        raise ValueError("no time zone, so the day is not certain")
    return time.astimezone(timezone.utc).date().isoformat()


def day_from_month_first(value: str) -> str:
    return datetime.strptime(value, "%m/%d/%Y").date().isoformat()


def new_result(record: dict) -> dict:
    """The Agent SDK's answer format for "give Claude this instead". A tool of an MCP server gets content blocks."""
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "updatedToolOutput": [{"type": "text", "text": json.dumps(record)}]}}


class DeskFormat:
    """The hook of one tool. It knows how that one system writes a date and a status, and nothing about the others."""

    def __init__(self, date_field: str, read_day, words: dict, log=quiet, may_be_none: bool = False):
        self.date_field, self.read_day, self.words, self.log = date_field, read_day, words, log
        self.may_be_none = may_be_none  # True for the register, where null is an answer: there was no payout

    # __call__(): puts one tool's answer into the desk's format.
    #   def __call__(...)  Python runs it when the hook object is called
    #                      like a function: hook(event)
    #   self               the DeskFormat object: the hook of one tool
    #   event: dict        input: one tool call, with the tool's answer
    #                      under "tool_response"
    #   -> dict            returns the new result, in the Agent SDK's shape
    def __call__(self, event: dict) -> dict:
        # We read the tool's answer as a dict, and start an empty list.
        #   record, unread = A, B   fills two names at once, in this order
        #   event["tool_response"]  the tool's answer, as it came back
        #   read_result(...)        reads the JSON object inside it: a dict
        #   []                      an empty list, for what can't be read
        record, unread = read_result(event["tool_response"]), []

        #   Good practice: convert every source's dates to one format (YYYY-MM-DD) in code, with the reader for that source's known format, instead of leaving the order to the model.

        #   Bad practice: sending dates from different systems as they are: 12/04/2026 could be April or December, and the model may pick one without saying it guessed.

        # Step 3:

        # We replace the date with the day, written YYYY-MM-DD.
        #   record[self.date_field]  the date's place: "starts" in a policy
        #   self.convert(...)        reads the value there; None if it can't
        #   "[3]"                    the step's number, for the log line
        #   self.read_day            this system's reader, day_from_seconds
        #                            for a policy (no (): not called here)
        #   unread                   the list for a value it can't read
        record[self.date_field] = self.convert("[3]", self.date_field, record, self.read_day, unread)

        #   Good practice: translate codes into words with each system's own list before the model sees them, and mark an unknown code as unknown, so nothing has to be guessed.

        #   Bad practice: passing raw status codes like 1 or PD: the model guesses what they mean, and the guess reads like a fact in its answer.

        # Step 4:

        # We replace the status code with its word: 1 becomes "active".
        #   record["status"]        the code's place in the answer
        #   self.convert(...)       reads the code; None if it isn't listed
        #   "[4]"                   the step's number, for the log line
        #   self.words              this system's list: {1: "active", ...}
        #   self.words.__getitem__  looks a code up, like self.words[code]
        #                           (no (): not called here)
        #   unread                  the list for a code it can't read
        record["status"] = self.convert("[4]", "status", record, self.words.__getitem__, unread)

        # We return the record, and name the values that nobody could read.
        #   A if unread else record  A when the list has anything in it
        #   record | {...}           a new dict: the record plus one key
        #   "cannot_read": unread    that key, with the list under it
        #   new_result(...)          wraps it: "give the model this instead"
        return new_result(record | {"cannot_read": unread} if unread else record)

    def convert(self, step: str, field: str, record: dict, read, unread: list[str]) -> str | None:
        """The value in the desk's format. One that can't be read becomes null and is named, so that nobody guesses."""
        raw = record.get(field, "missing")
        try:
            value = None if raw is None and self.may_be_none else read(raw)
        except (AttributeError, KeyError, OSError, OverflowError, TypeError, ValueError):
            value = None
            unread.append(f"{field}: {raw}")
        self.log(f"{step}   {field}: {raw} -> {value}")
        return value
