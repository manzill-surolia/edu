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

    def __call__(self, event: dict) -> dict:
        record, unread = read_result(event["tool_response"]), []
        # Step 3: Normalize heterogeneous data formats: turn each system's date into a day, read in that system's format.
        #
        #   Three systems write dates three ways: the policy system in Unix timestamps (1685577600), the claims system in ISO 8601 (2026-12-03T21:15:00Z), the payout register month first (12/04/2026). The value alone can't show its format: 12/04/2026 is 4 December, or 12 April. Only the hook of that one system knows which.
        #
        #   Good practice: convert every source's dates to one format (YYYY-MM-DD) in code, with the reader for that source's known format, instead of leaving the order to Claude.
        #   Bad practice: sending dates from different systems as they are: 12/04/2026 could be April or December, and Claude may pick one without saying it guessed.
        #
        #   So each DeskFormat hook is given its own system's reader, day_from_seconds, day_from_iso or day_from_month_first, and writes the day as YYYY-MM-DD: convert(step, field, record, read, unread) reads it.
        # self.read_day is this system's reader; a value it can't read becomes null and is named in unread, so nobody guesses.
        record[self.date_field] = self.convert("[3]", self.date_field, record, self.read_day, unread)

        # Step 4: Turn numeric status codes into words: 1 becomes active, PD becomes paid.
        #
        #   A status of 1 or PD says nothing to Claude, and a guess would look like a fact: is 2 "on hold" or "ended"? Each system has its own list of codes, and only that list says what a code means.
        #
        #   Good practice: translate codes into words with each system's own list before Claude sees them, and mark an unknown code as unknown, so nothing has to be guessed.
        #   Bad practice: passing raw status codes like 1 or PD: Claude guesses what they mean, and the guess reads like a fact in its answer.
        #
        #   So each hook has its system's words, such as {1: "active", 2: "on hold", 3: "ended"}, and a code that isn't on the list stays unknown and is named in cannot_read: convert(step, field, record, read, unread) does it.
        # self.words.__getitem__ looks the code up; one that isn't on the list raises KeyError, so convert() makes it null and names it.
        record["status"] = self.convert("[4]", "status", record, self.words.__getitem__, unread)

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
