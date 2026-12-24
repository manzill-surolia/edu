"""For batches/batch_desk.py: a stand-in for the API, with an ordinary call and with batches, as the SDK has them.

It is not a measurement of Claude, and its times are made up. What a request gets depends on the request alone, with one
exception: the courier's slip meets a server error in the first batch. A document of more than 800 characters is "too long",
so that three short pages can play a file of hundreds. The results of a batch come back with the shortest request first.
The answers are those of the other days: check_day.py reads the invoices, and Noordzee's date is still wrong until the exact
error comes back, or until the prompt says that a date with dots puts the day first. review_day.py reviews the pull request."""

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from claude_env import reply, tool_use
from demo.check_day import CASES, paper, scripted_claude
from demo.record_day import READ, facts, line
from demo.review_day import scripted_review

DAY_FIRST = "puts the day first"  # words of the rule in batches/sample.py: with it, Noordzee's date is read right at once

MOST = 800  # characters of a document that this stand-in takes. A real request holds hundreds of pages
FOUR_O_CLOCK, EIGHT_O_CLOCK = (datetime(2026, 4, 1, hour, 0, tzinfo=timezone.utc) for hour in (16, 20))
RIGHT_AT_ONCE = ("Blum Flowers", "LANTERN CLEANING")  # Task 4.4 shows what happens when these two are read badly
TWO_MORE = {  # words of the document -> its record, for two that check_day.py doesn't know
    "Quick Courier": paper(READ["Quick Courier"]),
    "STATEMENT OF ACCOUNT": paper(READ["STATEMENT OF ACCOUNT"], kind="other", kind_detail="statement of account"),
}


def parcels(day, number, amount):
    return line(f"March {day}, {number} parcels", number, None, amount)


def freight(**more):
    """What stands at the top of every page of the long invoice."""
    return paper(facts("invoice", "Pier Freight", "PF-9060", None, None), **more)


PAGES = {  # the page's number -> its record. What stands on another page is null
    "1": freight(invoice_date="2026-03-30", due_date="2026-04-29",
                 lines=[parcels(2, 12, 54.0), parcels(4, 9, 40.5), parcels(6, 15, 67.5), parcels(9, 16, 72.0)]),
    "2": freight(lines=[parcels(11, 20, 90.0), parcels(13, 11, 49.5), parcels(17, 14, 63.0), parcels(19, 18, 81.0)]),
    "3": freight(lines=[parcels(24, 10, 45.0), parcels(26, 13, 58.5), line("Fuel, all of March", None, None, 9.0)], stated_total=630.0),
}
WHOLE = PAGES["1"] | {"lines": [row for page in PAGES.values() for row in page["lines"]], "stated_total": 630.0}


def answer(**request):
    """Claude's reply to one request, in a batch or in a call."""
    if "tools" not in request:
        return scripted_review(**request)
    message, name = request["messages"][0]["content"], request["tools"][0]["name"]
    if page := re.search(r"This is page (\d) of 3", message):
        return reply("tool_use", tool_use("t1", name, PAGES[page[1]]))
    if record := next((record for words, record in [*TWO_MORE.items(), ("Pier Freight", WHOLE)] if words in message), None):
        return reply("tool_use", tool_use("t1", name, record))
    right_now = RIGHT_AT_ONCE + (("Noordzee Linnen",) if DAY_FIRST in request["system"] else ())
    if case := next((case for case in CASES if case[0] in message and case[0] in right_now), None):
        _, record, repairs, _ = case
        for better in repairs.values():
            record = record | better
        return reply("tool_use", tool_use("t1", name, record))
    return scripted_claude(**request)


def errored(kind, message):
    """The kind of error sits two levels down: result.error is the API's whole reply, result.error.error the error in it."""
    return SimpleNamespace(type="errored", error=SimpleNamespace(type="error", error=SimpleNamespace(type=kind, message=message)))


def too_long(params):
    document = re.search(r"<document>\n(.*?)\n</document>", params["messages"][0]["content"], re.S)
    return document is not None and len(document[1]) > MOST


class CallError(Exception):
    """An ordinary call raises an error where a batch returns an "errored" result. It has what the SDK's errors have."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.type, self.request = kind, None


class BatchAPI:
    """client.messages.create, client.messages.batches and client.with_options."""

    def __init__(self, started=FOUR_O_CLOCK, minutes=38, answer=answer):
        self.time, self.minutes, self.answer = started, minutes, answer
        self.calls: list[dict] = []  # the ordinary calls: what the code sent
        self.batches: list[list[dict]] = []  # and the requests of each batch
        self.messages = SimpleNamespace(create=self._create, batches=SimpleNamespace(
            create=self._create_batch, retrieve=self._retrieve, results=self._results))
        self._ended, self._times, self._looks = {}, {}, Counter()

    def with_options(self, **options):
        return self

    def _create(self, **request):
        self.calls.append(request)
        if too_long(request):
            raise CallError("invalid_request_error", "prompt is too long")
        return self.answer(**request)

    def _create_batch(self, requests):
        self.batches.append(requests)
        name = f"batch_{len(self.batches)}"
        done = sorted(requests, key=lambda r: len(r["params"]["messages"][0]["content"]))
        self._ended[name] = [SimpleNamespace(custom_id=r["custom_id"], result=self._result(r["params"])) for r in done]
        begun, self.time = self.time, self.time + timedelta(minutes=self.minutes)
        self._times[name] = [begun, self.time]
        return self._batch(name, "in_progress")

    def _retrieve(self, name):
        self._looks[name] += 1
        return self._batch(name, "ended" if self._looks[name] > 1 else "in_progress")

    def _batch(self, name, status):
        begun, ended = self._times[name]
        return SimpleNamespace(id=name, processing_status=status, created_at=begun, ended_at=ended if status == "ended" else None)

    def _results(self, name):
        return iter(self._ended[name])

    def _result(self, params):
        if too_long(params):
            return errored("invalid_request_error", "prompt is too long")
        if "Quick Courier" in params["messages"][0]["content"] and len(self.batches) == 1:
            return errored("api_error", "Internal server error")
        return SimpleNamespace(type="succeeded", message=self.answer(**params))
