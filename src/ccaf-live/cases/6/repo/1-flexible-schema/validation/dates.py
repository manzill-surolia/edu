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


# settle(): decides whether one record's date is kept: the code reads the printed date again and compares it with the model's.
#   def settle(...)  makes a function with this name; route() in
#                    validation/routing.py calls it for every record
#   record: dict     input: the record from the model's tool call, with
#                    "claimDateRaw": "01/15/2024"
#   form: str        input: the claim form's text, with "claim_id  CLM-2001"
#   -> tuple[...]    returns a pair: the date that is kept and "", or
#                    None and why a person has to look at the form
def settle(record: dict, form: str) -> tuple[str | None, str]:
    # We take the date as the form prints it from the record: raw, such as "01/15/2024".
    raw = record["claimDateRaw"]

    # We take the model's ISO date, such as "2024-01-15": claude.
    claude = record["claimDateNormalized"]

    # We take how sure the model said it was, such as "certain": sure.
    sure = record["dateConfidence"]

    # If the model copied no date (raw is None), we keep no date and say so.
    if raw is None:
        return None, "Claude found no claim date"

    # We start an empty list for the form's lines that print the raw text.
    lines = []

    # We go through the form's lines one at a time: splitlines() cuts the text at each line end.
    for line in form.splitlines():
        # If printed() finds the raw text in this line as a whole, we keep the line.
        if printed(raw, line):
            lines.append(line)

    # If no line of the form holds that text, the model didn't copy it from the form, so no date is kept.
    if not lines:
        return None, f'"{raw}" is not printed in the form'

    #   Good practice: re-check in code every value the model converted that matters, against the source text, because the model can call an ambiguous reading "certain".

    #   Bad practice: keeping the model's date because it said "certain": a date such as 05/06/2024, which can mean two days, is stored as if somebody knew it.

    # Step 5:

    # printed_order() finds the order the form prints beside the date: "MM/DD/YYYY", "DD/MM/YYYY", or None when it prints none.
    order = printed_order(raw, lines)

    # readings() lists every ISO date the raw text can mean in that order: ["2024-01-15"], or two dates when the order is unknown.
    possible = readings(raw, order)

    # Two readings, such as 03/04/2024 with no order printed: nobody can tell the day, so no date is kept and we name both dates.
    if len(possible) == 2:
        return None, f'"{raw}" can be {possible[0]} or {possible[1]}'

    # A text the code can't read as a date (an empty list) is not kept either, and a person looks at the form.
    if not possible:
        return None, f'"{raw}" is not a date the code can read'

    # One reading: the model's claimDateNormalized must be that same date, said certain or probable; if not, the date is dropped and we say what each side gave.
    #   claude != possible[0]                the model's date is another day
    #   sure not in ("certain", "probable")  or it said "unclear" or nothing
    #   claude or "null"                     its date, or "null" for None
    if claude != possible[0] or sure not in ("certain", "probable"):
        return None, f'"{raw}" reads as {possible[0]}, but Claude gave {claude or "null"} ({sure or "null"})'

    # Both arrived at the same date: we keep it, with an empty reason.
    return claude, ""
