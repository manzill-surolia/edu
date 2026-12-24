"""
What Oakrow asks Claude for in a month: each kind of work, when its result is needed, and how much text goes in and out.

The figures are made up, like everything in backend/. In a real office they come from the usage page of the Claude Console,
and the hours come from the people who need the results.
"""

from __future__ import annotations

from datetime import timedelta
from typing import NamedTuple


class Work(NamedTuple):
    name: str
    needed_in: timedelta  # from the moment the work is there until somebody needs the result
    own_tools: bool  # Claude calls tools of ours, and needs their results before it can go on
    times: int  # a month
    tokens_in: int  # each time
    tokens_out: int


MONTH = [
    Work("review of a change", timedelta(minutes=5), False, 120, 6_000, 2_000),  # nobody can merge before it is there
    Work("office question", timedelta(minutes=1), False, 900, 2_000, 300),
    Work("tracing a payment", timedelta(hours=36), True, 40, 60_000, 5_000),  # searches the mail, then reads the ledger, and so on
    Work("invoice", timedelta(hours=30), False, 6_000, 2_500, 1_200),  # what the shops were promised
    Work("report for a shop", timedelta(days=5), False, 80, 30_000, 4_000),
]
