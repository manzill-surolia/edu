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
        # Step 3: Turn the date into a day, read in this system's own format.
        #   Why: the value can't show its format: 12/04/2026 is April or December.
        #   - This hook belongs to one tool, so to one system, and knows its format.
        record[self.date_field] = self.convert("[3]", self.date_field, record, self.read_day, unread)

        # Step 4: Turn the status code into a word.
        #   Why: a 1 or PD says nothing to Claude, and a guess would look like a fact.
        #   - A code that is not on the list stays unknown and is named.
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
