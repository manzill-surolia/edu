"""
Work of Claude that people did again, to see how often it is right: values from invoices, checks of findings, and samples.

For this test each answer also had a confidence, from 0 to 1. Every row says how sure Claude was (0.8 stands for 0.8 up to
0.9), how many answers there were, and how many of them a person found right. The figures are made up, like everything in
backend/. In a real office they come from the records that somebody has read again.
"""

from __future__ import annotations

from typing import NamedTuple


class Rows(NamedTuple):
    sure: float  # from this confidence up to the next row's
    read: int  # answers with it
    right: int  # and how many of them a person found right


def rows(*counts: tuple[int, int]) -> list[Rows]:
    """The counts for 0.9, 0.8, 0.7 and 0.6, in this order."""
    return [Rows(sure, *count) for sure, count in zip((0.9, 0.8, 0.7, 0.6), counts, strict=True)]


VALUES = {  # February: 1,000 invoices, by the kind of document and the field
    "PDF": {
        "supplier": rows((600, 597), (80, 79), (15, 14), (5, 4)),
        "number": rows((610, 608), (70, 69), (15, 14), (5, 3)),
        "date": rows((590, 587), (85, 83), (18, 16), (7, 4)),
        "total": rows((620, 618), (65, 64), (12, 11), (3, 2)),
    },
    "mail": {
        "supplier": rows((150, 148), (50, 44), (30, 19), (10, 4)),
        "number": rows((190, 189), (30, 29), (15, 12), (5, 2)),
        "date": rows((160, 158), (45, 40), (25, 18), (10, 3)),
        "total": rows((200, 199), (25, 24), (10, 8), (5, 3)),
    },
    "scan": {
        "supplier": rows((30, 21), (15, 8), (10, 4), (5, 1)),
        "number": rows((25, 16), (15, 7), (12, 4), (8, 1)),
        "date": rows((25, 15), (15, 7), (12, 3), (8, 1)),
        "total": rows((28, 19), (16, 8), (10, 3), (6, 1)),
    },
}

VERDICTS = {  # earlier checks of findings, by what it takes to see the problem: was the verdict what the developers decided?
    "one file": rows((90, 89), (60, 58), (30, 28), (20, 13)),
    "two files": rows((30, 29), (20, 16), (15, 10), (15, 7)),
}

MONTHS = ("March", "April", "May")
SAMPLES = {  # values that nobody had to check: 100 of each kind and field, read again every month. How many were wrong?
    ("PDF", "supplier"): (0, 1, 0), ("PDF", "number"): (0, 0, 0), ("PDF", "date"): (1, 0, 1), ("PDF", "total"): (0, 0, 0),
    ("mail", "supplier"): (2, 1, 6), ("mail", "number"): (0, 1, 1), ("mail", "date"): (2, 1, 2), ("mail", "total"): (1, 0, 1),
}
