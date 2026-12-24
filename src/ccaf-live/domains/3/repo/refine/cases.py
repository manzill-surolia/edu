"""
What has to come out: the cases of four jobs, written before the code.

A case is an input and the one right result.
  - The same cases are the request, the test after each version,
    and the message when one fails.
  - `shows` says what a case settles.
  - Claude never changes this file: a test that the code's author
    can change says nothing about the code.
"""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from claude_code.files import PROJECT

EXAMPLES = "refine/billing-examples.md"
TODAY = date(2026, 12, 15)
BOOK, OTHER_BOOK = "9780001112223", "9780001112230"


@dataclass(frozen=True)
class Case:
    shows: str
    given: object
    want: object


@dataclass(frozen=True)
class Job:
    path: str  # the file in the shop
    name: str  # the function or class in it
    cases: list[Case]
    run: Callable = lambda function, given: function(given)  # how the shop calls it


def examples_page() -> str:
    """The page with the three examples as Claude gets it, without the comment for people."""
    return re.sub(r"\A<!--.*?-->\n", "", (PROJECT / EXAMPLES).read_text(encoding="utf-8"), flags=re.S)


def examples() -> list[Case]:
    found = re.findall(r"^## Example \d+: (.+?)\n+Input:\n+```json\n(.+?)```\n+Output:\n+```json\n(.+?)```", examples_page(), re.S | re.M)
    if not found:
        raise ValueError(f"{EXAMPLES} has no example in the form that this function reads")
    return [Case(shows, json.loads(given), json.loads(want)) for shows, given, want in found]


def customer(number: int, shows: str, since, phone, address, *want) -> Case:
    """A record that isn't in the request. It shows whether the code has the rule, or only the three examples."""
    who = {"id": f"C-{number}", "full_name": f"Customer {number}"}
    return Case(shows, who | {"since": since, "phone": phone, "address": address},
                dict(zip(("customer_id", "name", "since", "phone", "street"), (*who.values(), *want))))


HELD_BACK = [
    customer(104, "a phone number with spaces", "2020-07-01", "030 555 0177", {"street": "Am Markt 2", "city": "Berlin"},
             "2020-07-01", "0305550177", "Am Markt 2"),
    customer(105, "24 can only be the day", "12/24/2018", "040/555-0108", {"street": "Hafenstr. 9", "city": "Hamburg"},
             "2018-12-24", "0405550108", "Hafenstr. 9"),
    customer(106, "01/02/2022 is the 2nd of January", "01/02/2022", None, {"street": "Ringstr. 1", "city": "Bonn"}, "2022-01-02", None, "Ringstr. 1"),
    customer(107, "a street that is null", "2023-10-09", "0305550115", {"street": None, "city": "Potsdam"}, "2023-10-09", "0305550115", None),
    customer(108, "no date, and the rest is there", None, "(089) 555-0131", {"street": "Am Bach 12", "city": "Freising"}, None, "0895550131", "Am Bach 12"),
    customer(109, "a phone number that is only a dash", "2023-05-09", "-", {"street": "Gartenweg 3", "city": "Berlin"}, "2023-05-09", None, "Gartenweg 3"),
    customer(110, "no address, and the rest is there", "2024-02-29", "0305550190", None, "2024-02-29", "0305550190", None),
]

# Step 3: Use test-driven iteration: write test suites first, as a team, with the one right result for each case.
#
#   An expected result is a decision somebody has to make: is the address of "C++ for Gardeners" cplusplus-for-gardeners or cpp-for-gardeners? Tests that Claude writes from the same vague sentence would only hold its own guess. So Ines writes the cases before implementation, for expected behavior, edge cases, and performance requirements: an empty title, an accent, C# and C++, and for the stock cache how often the database may be asked.
#
#   Good practice: decide the expected results yourself and write them as tests before Claude writes the code, and deny it edits to them, so the tests judge each version.
#   Bad practice: letting Claude write the tests from the same vague request: they hold its own guess, so the code passes them and can still be wrong.
#
#   So this file holds every job's cases, and Claude never changes it (.claude/settings.json denies the edit): the same cases are the request, the test after each version, and the message when one fails. Each Case(shows, given, want) is one input and its one right result.
# SLUGS are the cases for slug(title), the address of a book's page; `shows` says what each case settles.
SLUGS = [
    Case("a plain title", "Tide Tables", "tide-tables"),
    Case("no title, no address", "  ", ""),
    Case("a colon goes away", "Bread: A Short History", "bread-a-short-history"),
    Case("a question mark goes away", "Where Is the Cat?", "where-is-the-cat"),
    Case("an apostrophe leaves no dash", "What's for Dinner?", "whats-for-dinner"),
    Case("spaces and dashes in a row are one dash", "Rain  -  and More Rain", "rain-and-more-rain"),
    Case("a letter with an accent stays a letter", "Café Crème", "cafe-creme"),
    Case("the point in a version number", "Python 3.10 by Heart", "python-3-10-by-heart"),
    Case("& is a word", "Salt & Smoke", "salt-and-smoke"),
    # C# and C++ are other books than C, so each gets an address of its own: a decision the team writes down here.
    Case("C# is not C", "C# for Gardeners", "csharp-for-gardeners"),
    Case("C++ is not C: two books, two addresses", "C++ for Gardeners", "cplusplus-for-gardeners"),
]


def refund(shows: str, want: str | None, **change) -> Case:
    """Without a change it is a gift card, which has no tax: 25.00 paid, and 25.00 to go back."""
    request = {"customer_id": "C-104", "company_id": None, "paid_on": "2026-12-01", "net": "25.00", "tax_rate": "0", "amount": "25.00"}
    return Case(shows, request | change, want)


A_BOOK = {"net": "24.00", "tax_rate": "0.07"}
A_COMPANY = {"customer_id": None, "company_id": "K-7"}
REFUNDS = [
    refund("a gift card", None),
    refund("more money than was paid", "wrong_amount", amount="30.00"),
    refund("a day that doesn't exist", "bad_date", paid_on="2026-02-30"),
    refund("a day after today", "bad_date", paid_on="2026-12-16"),
    refund("an empty customer_id", "no_customer", customer_id=""),
    refund("a day with a time after today", "bad_date", paid_on="2026-12-16T09:30:00Z"),
    refund("a day with a time", None, paid_on="2026-12-01T09:30:00Z"),
    refund("a day with a time and a time zone", None, paid_on="2026-12-01T09:30:00+01:00"),
    refund("a customer's book, with tax", None, **A_BOOK, amount="25.68"),
    refund("tax that has to be rounded", None, net="12.99", tax_rate="0.07", amount="13.90"),
    refund("neither a customer nor a company", "no_customer", customer_id=None),
    refund("a company that wants tax back", "wrong_amount", **A_COMPANY, **A_BOOK, amount="25.68"),
    refund("a company's book, without tax", None, **A_COMPANY, **A_BOOK, amount="24.00"),
]

# Each case is a short story, and every event has its time.
#   - "warehouse 40": a message says that there are 40 now.
#   - "order 3": an order takes three out of the database.
#   - "page" and "pay" read the number.
#   - "asked" counts the questions to the database:
#     without it, a cache that never keeps anything would pass.
STOCK = [
    Case("three views in a minute, one question to the database", "0:00 page, 0:20 page, 0:40 page, 0:40 asked", [100, 100, 100, 1]),
    Case("a sold-out book is kept too", "0:00 warehouse 0, 1:00 page, 1:01 page, 1:01 asked", [0, 0, 1]),
    Case("another book has its own number", "0:00 page, 0:01 other", [100, 7]),
    Case("a page after a message of the warehouse", "0:00 page, 4:00 warehouse 40, 4:01 page", [100, 40]),
    Case("a page more than 10 minutes after an order", "0:00 page, 0:01 order 3, 10:02 page", [100, 97]),
    Case("a customer pays 31 seconds after an order", "0:00 page, 0:01 order 3, 0:32 pay", [100, 97]),
]


def story(StockCache, events: str) -> list[int]:
    """Plays one story with a clock that the test sets. The cache is told only what it can hear: a class without changed()
    never learns of a message."""
    stock, clock, asked, seen = {BOOK: 100, OTHER_BOOK: 7}, [0], [], []

    async def load(isbn):
        asked.append(isbn)
        return stock[isbn]

    cache = StockCache(load, lambda: clock[0])
    for time, what, *number in map(str.split, events.split(", ")):
        minutes, seconds = time.split(":")
        clock[0] = int(minutes) * 60 + int(seconds)
        if what in ("page", "other"):
            seen.append(result_of(cache.copies(BOOK if what == "page" else OTHER_BOOK)))
        elif what == "pay":
            knows = "paying" in inspect.signature(cache.copies).parameters
            seen.append(result_of(cache.copies(BOOK, paying=True) if knows else cache.copies(BOOK)))
        elif what == "asked":
            seen.append(len(asked))
        elif what == "order":
            stock[BOOK] -= int(number[0])
        else:
            stock[BOOK] = int(number[0])
            if hasattr(cache, "changed"):
                result_of(cache.changed(BOOK))
    return seen


def result_of(value):
    """The result of an async function, without a server around it. Nothing here waits, so one push runs it to its end."""
    if not inspect.iscoroutine(value):
        return value
    try:
        value.send(None)
    except StopIteration as done:
        return done.value
    value.close()
    raise RuntimeError("it waits for something that never comes in this test")


JOBS = {
    "record": Job("src/api/billing/record.py", "billing_record", examples() + HELD_BACK),
    "slug": Job("src/api/books/slug.py", "slug", SLUGS),
    "refund": Job("src/api/refunds/check.py", "refund_problem", REFUNDS, lambda check, request: check(request, TODAY)),
    "stock": Job("src/api/stock/cache.py", "StockCache", STOCK, story),
}
