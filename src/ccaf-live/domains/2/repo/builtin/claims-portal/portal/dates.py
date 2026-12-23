"""Dates as customers write them: 2026-11-12 or 12.11.2026."""

import re


def read_date(text):
    if found := re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", text.strip()):
        return "-".join(found.groups())
    if found := re.fullmatch(r"(\d\d?)\.(\d\d?)\.(\d{4})", text.strip()):
        day, month, year = found.groups()
        return f"{year}-{int(month):02}-{int(day):02}"
    raise ValueError(f"{text!r} is not a date")
