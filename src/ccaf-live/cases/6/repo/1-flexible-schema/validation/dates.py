"""
The date check: code reads the printed text again by itself.

It accepts a date only when the text has one reading.
  - Claude finds the date in any layout and converts it.
  - This file reads the same few characters again, by fixed rules.
  - Both must arrive at the same date. If not, no date is kept and a
    person looks at the form.
"""

from __future__ import annotations

import re
from datetime import date

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
NUMBERS = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})")  # 01/15/2024
WORDS = re.compile(r"(?:([a-z]{3,9})\.? (\d{1,2})|(\d{1,2}) ([a-z]{3,9})\.?),? (\d{4})", re.I)  # Jan 15, 2024 or 15 Jan 2024
MONTH_FIRST, DAY_FIRST = "MM/DD/YYYY", "DD/MM/YYYY"  # what a form can print beside the field


def iso(year: str, month, day: str) -> str | None:
    """The ISO date, or None when there is no such day (month 15, February 30)."""
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def readings(raw: str, order: str | None = None) -> list[str]:
    """Every date this text can mean: one, two ("03/04/2024"), or none when the code doesn't know the format."""
    text, options = " ".join(raw.split()), []
    if found := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text):
        options = [found.groups()]
    elif found := NUMBERS.fullmatch(text):
        first, second, year = found.groups()
        options = [(year, first, second)] * (order != DAY_FIRST) + [(year, second, first)] * (order != MONTH_FIRST)
    elif found := WORDS.fullmatch(text):
        before, day_after, day_before, after, year = found.groups()
        word = (before or after).lower()
        options = [(year, n, day_after or day_before) for n, month in enumerate(MONTHS, 1) if month.startswith(word)]
    return sorted({day for day in (iso(*option) for option in options) if day})


def printed(value: str, text: str) -> bool:
    """Is the value in the text as a whole? "5/01/2024" is not in "15/01/2024", and CLM-100 is not in CLM-1001."""
    value, text = " ".join(value.split()), " ".join(text.split())
    return bool(value) and re.search(rf"(?<![\w/-]){re.escape(value)}(?![\w/-])", text) is not None


def printed_order(raw: str, lines: list[str]) -> str | None:
    """The order the form prints right beside this date. Everywhere the date is printed, it has to be the same one."""
    text = re.escape(" ".join(raw.split()))
    beside = re.compile(rf"({MONTH_FIRST}|{DAY_FIRST})\W*{text}|{text}\W*({MONTH_FIRST}|{DAY_FIRST})", re.I)
    found = [beside.search(" ".join(line.split())) for line in lines]
    orders = {(hit[1] or hit[2]).upper() if hit else None for hit in found}
    return orders.pop() if len(orders) == 1 else None


# We define settle(): it returns a pair (-> tuple): the date that is kept and an empty text, or None and why a person has to look at the form.
def settle(record: dict, form: str) -> tuple[str | None, str]:
    # We take three fields from the record: the date as printed (raw), the model's ISO date (claude) and how sure it said it was (sure).
    raw, claude, sure = record["claimDateRaw"], record["claimDateNormalized"], record["dateConfidence"]

    # If the model copied no date (raw is None), we keep no date and say so.
    if raw is None:
        return None, "Claude found no claim date"

    # We keep the form's lines where printed() finds the raw text as a whole (the brackets are a short for loop).
    lines = [line for line in form.splitlines() if printed(raw, line)]

    # If no line of the form holds that text, the model didn't copy it from the form, so no date is kept.
    if not lines:
        return None, f'"{raw}" is not printed in the form'

    #   Good practice: re-check in code every value the model converted that matters, against the source text, because the model can call an ambiguous reading "certain".

    #   Bad practice: keeping the model's date because it said "certain": a date such as 05/06/2024, which can mean two days, is stored as if somebody knew it.

    # Step 5:

    # printed_order() finds the order the form prints beside the date (MM/DD/YYYY or DD/MM/YYYY), and readings() lists every ISO date the text can mean with it.
    possible = readings(raw, printed_order(raw, lines))

    # Two readings, such as 03/04/2024 with no order printed: nobody can tell the day, so no date is kept and we name both dates.
    if len(possible) == 2:
        return None, f'"{raw}" can be {possible[0]} or {possible[1]}'

    # A text the code can't read as a date (an empty list) is not kept either, and a person looks at the form.
    if not possible:
        return None, f'"{raw}" is not a date the code can read'

    # One reading: the model's claimDateNormalized must be that same date, said certain or probable, or it is dropped and we say what each side gave.
    if claude != possible[0] or sure not in ("certain", "probable"):
        return None, f'"{raw}" reads as {possible[0]}, but Claude gave {claude or "null"} ({sure or "null"})'

    # Both arrived at the same date: we keep it, with an empty reason.
    return claude, ""
