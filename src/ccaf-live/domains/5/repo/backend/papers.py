"""
Seven papers about the bank's market, each with a name, an address and the day on which it came out. All of it is made up.

They don't fit together, as real papers don't: two of them count different things, one only repeats another one, and one asks a
question again after five years. The seventh is a table of the supervisor's register, and our key may not read it (market.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend import market


@dataclass(frozen=True)
class Paper:
    name: str
    url: str
    published: str = ""  # an ISO date. A table of the register has none, because it changes all the time
    text: str = ""
    table: str = ""  # the text is in this table of the register


PAPERS = [
    Paper("Rate Portal Index", "https://rate-portal.example/index/2026-04", "2026-04-02",
          "Index of the month. The average savings account in the state pays 3.1% a year. We count what 25 banks offer to new "
          "customers on April 1, 2026. Banks that sell only in their branches are not on the portal."),
    Paper("State Bulletin 7", "https://bank-supervisor.example/bulletins/7", "2026-03-27",
          "The average savings account in the state pays 2.4% a year. All 61 banks have told us what their existing accounts paid "
          "at the end of February 2026. A personal loan over 60 months had a median cost of 8.1% a year."),
    Paper("Market Study MS-26", "https://library.example/studies/ms-26", "2026-04-08",
          " ".join(text for _, _, text in (market.STUDIES["MS-26"][chapter] for chapter in "12"))),
    Paper("Fairmont Daily", "https://fairmont-daily.example/2026/04/14/savers", "2026-04-14",
          "Good news for savers: the average savings account in the state now pays 3.1% a year, says the Rate Portal Index. Many "
          "customers have not heard of it yet."),
    Paper("Customer Panel 2021", "https://customer-panel.example/2021", "2021-06-15",
          "31% of bank customers do most of their banking on a phone. 44% go to a branch at least once a month. We asked 1,200 "
          "customers in March 2021."),
    Paper("Customer Panel 2026", "https://customer-panel.example/2026", "2026-02-19",
          "58% of bank customers do most of their banking on a phone. 19% go to a branch at least once a month. We asked 1,500 "
          "customers in January 2026."),
    Paper("Credit union table", "https://bank-supervisor.example/register/credit-unions", table="credit unions"),
]


def names_with(figure: float) -> list[str]:
    """The papers in which this percentage stands. For checks only: no request to Claude holds it."""
    return [paper.name for paper in PAPERS if re.search(rf"(?<![\d.,]){re.escape(f'{figure:g}')}%", paper.text)]
