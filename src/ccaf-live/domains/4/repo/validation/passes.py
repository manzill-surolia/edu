"""
An invoice read page by page: ids keep together what belongs together.

Page 1 of the lamp invoice has deliveries to two shops; page 2 credits.
  - Each page is a request of its own; the second knows nothing
    of the first.
  - So code gives every delivery an id, page 2 is read with the list,
    and each credit names the one it belongs to.
  - An unknown id is an error like any other: it goes back through
    retry.py.
"""

from __future__ import annotations

import re
from functools import partial
from typing import NamedTuple

from backend import store
from backend.invoices import pages_of
from examples.example_desk import file_record, shown
from extraction.request import tool_request
from validation.checks import Found, amounts_in, listed, unprinted
from validation.retry import Checked, checked_record
from validation.tools import CREDITS, DELIVERIES, PAPER

ASK_DELIVERIES = "This is page 1. Record every delivery on it, with one call of the tool."
ASK_CREDITS = """This is page 2. Page 1 had these deliveries:
<deliveries>
{known}
</deliveries>
Record every credit on page 2, each with the id of its delivery, with one call of the tool."""
HEAD = ("supplier", "invoice_number", "invoice_date")  # page 1 names them for the whole invoice


class ByPage(NamedTuple):
    deliveries: dict[str, dict]  # its id -> the delivery
    credits: list[dict]
    pages: list[Checked]


# We define read_by_page(): it reads page 1 of one invoice and, if no error is left on it, page 2, each in its own checked request, and returns a ByPage.
def read_by_page(client, document: str) -> ByPage:
    # pages_of(document) gives the text of its two pages.
    first, second = pages_of(document)

    # page_request() asks for the deliveries of page 1 alone (DELIVERIES); checked_record() sends it and checks them with check_deliveries() (partial() fills in the page's text).
    page1 = checked_record(client, page_request(document, first, DELIVERIES, ASK_DELIVERIES), partial(check_deliveries, text=first))

    #   Good practice: when the model must refer to items, give them ids made in code (D1, D2) and ask it to name the id, so code can check every reference.

    #   Bad practice: letting the model point to items by describing them: two items can share a description, so a link goes to the wrong one and code can't check it.

    # Step 6:

    # Code gives every delivery an id, D1, D2 ..., counted by enumerate() from 1 (the braces are a short for loop that makes a dict).
    deliveries = {f"D{n}": delivery for n, delivery in enumerate(page1.record["deliveries"], 1)}

    # With an error still left on page 1, there is nothing that page 2 could point to, so we return without credits and a person takes it from here.
    if page1.left:
        return ByPage(deliveries, [], [page1])

    # We write one line per delivery, its id first, then what, for which shop, when and how much; "\n".join puts them one under another.
    known = "\n".join(f"{i}: {d['what']}, for {d['shop']}, delivered on {d['delivered_on']}, {d['amount']:.2f}"
                      for i, d in deliveries.items())

    # checked_record() reads page 2 with that list in ASK_CREDITS, and check_credits() holds each credit's id against the deliveries.
    page2 = checked_record(client, page_request(document, second, CREDITS, ASK_CREDITS.format(known=known)),
                           partial(check_credits, text=second, deliveries=deliveries))

    # We return the deliveries by id, the credits of page 2, and the checked record of each page.
    return ByPage(deliveries, page2.record["credits"], [page1, page2])


def page_request(document: str, page: str, tool: dict, ask: str) -> dict:
    """The request of Task 4.3, with one page instead of the whole document."""
    return tool_request(document, [tool]) | {"messages": [{"role": "user", "content": f"<document>\n{page}\n</document>\n\n{ask}"}]}


def check_deliveries(record: dict, text: str) -> list[Found]:
    """The head of the invoice and every amount must be on page 1. The head goes through the check of a whole invoice."""
    head = dict.fromkeys(PAPER["input_schema"]["properties"]) | {"lines": []} | {field: record[field] for field in HEAD}
    return ([Found("not_printed", field, f"{field}: {value} is not on this page") for field, value in unprinted(head, text)]
            + amounts_differ("deliveries", [d["amount"] for d in record["deliveries"]], text))


def check_credits(record: dict, text: str, deliveries: dict[str, dict]) -> list[Found]:
    """Every credit points to a delivery that exists and is large enough, and the sum of both pages is the total."""
    credits, total = record["credits"], record["stated_total"]
    found = amounts_differ("credits", [c["amount"] for c in credits] + [total or 0], text)
    found += [Found("no_such_id", "for_delivery", f'{c["what"]}: "{c["for_delivery"]}" is no id. The ids are {", ".join(deliveries)}')
              for c in credits if c["for_delivery"] is not None and c["for_delivery"] not in deliveries]
    found += [Found("sum_differs", "for_delivery", f'the credits for {i} are {shown(back)}, but it cost {shown(d["amount"])}')
              for i, d in deliveries.items() if (back := credited(i, credits)) > d["amount"]]
    sum_of_both = round(sum(d["amount"] for d in deliveries.values()) - sum(abs(c["amount"]) for c in credits), 2)
    if total is not None and round(total, 2) != sum_of_both:
        found.append(Found("sum_differs", "stated_total", f"total {shown(total)}, but deliveries less credits are "
                           f"{shown(sum_of_both)}"))
    return found


def amounts_differ(field: str, read: list[float], text: str) -> list[Found]:
    """What was read against what the page prints, in both directions."""
    printed, have = amounts_in(text), [round(abs(amount), 2) for amount in read if amount]
    left_out = [amount for amount in printed if amount not in have]
    return ([Found("not_printed", field, f"{field}: {listed([amount])} is not on this page") for amount in have if amount not in printed]
            + ([Found("overlooked", field, f"{field}: the page also has {listed(left_out)}")] if left_out else []))


def file_by_page(document: str, whole: ByPage) -> None:
    """One invoice, so one record on the pay list. A credit without its delivery goes to a person."""
    left = [f for page in whole.pages for f in page.left]
    unknown = [c["what"] for c in whole.credits if c["for_delivery"] is None]
    if left or unknown:
        store.hand_over(document, left[0].says if left else f"for which delivery? {unknown[0]}")
        return
    head = whole.pages[0].record
    total = whole.pages[1].record["stated_total"]
    file_record(document, {f: head[f] for f in HEAD} | {"total": total})


def credited(delivery: str, credits: list[dict]) -> float:
    return round(sum(abs(c["amount"]) for c in credits if c["for_delivery"] == delivery), 2)


def shares(whole: ByPage) -> dict[str, float]:
    """What each shop pays: its deliveries, less the credits for them."""
    due: dict[str, float] = {}
    for i, delivery in whole.deliveries.items():
        due[delivery["shop"]] = round(due.get(delivery["shop"], 0) + delivery["amount"] - credited(i, whole.credits), 2)
    return due


def by_words(credit: dict, deliveries: dict[str, dict]) -> list[str]:
    """WRONG: joins a credit to a delivery by its words. Returns every id that fits, and it can be more than one."""
    goods = lambda what: re.sub(r"^\d+ +", "", what).casefold()
    return [i for i, d in deliveries.items() if goods(d["what"]) in credit["what"].casefold()]
