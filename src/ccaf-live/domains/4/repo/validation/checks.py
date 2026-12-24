"""
The checks: what a strict schema can't see, and when empty is right.

check() holds a record against itself and against its document.
  - A finding has a pattern, always in the same words to be counted,
    the field, and the sentence that goes back to Claude.
  - evidence() looks in the document for a value the record lacks.
  - Where it finds nothing, the empty field is no error.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from extraction.record_desk import disagrees, with_sum

NEEDED = ("supplier", "invoice_number", "invoice_date", "stated_total")  # no invoice can be paid without them
NAMED_BY = {  # a value that a document may not have -> the words with which a document names it, and then a digit
    "po_number": r"\b(?:po(?! box)|order)\b.*\d",
    "tax_id": r"\btax (?:id|no|number)\b.*\d",
    "due_date": r"\bdue\b(?!\s*\$).*\d|\bpay\b.*\bby\b.*\d",  # "TOTAL DUE $421.00" names no day
}
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


class Found(NamedTuple):
    pattern: str  # overlooked, not_printed, date_order, sum_differs or no_such_id
    field: str
    says: str


def check(record: dict, text: str) -> list[Found]:
    """What is wrong with the record of an invoice. [] says that it passed. Other papers go to a person anyway."""
    if record["kind"].casefold() != "invoice":
        return []

    # Step 3: Identify when retries will be ineffective: look in the document before asking again about an empty field.
    #
    #   A retry helps when the value is there and was misread or overlooked, like the line amounts of BF-61. It can't help when the information is simply absent from the source document, like a tax number that was never printed: asking again would only invite a made-up value.
    #
    #   Good practice: before retrying on an empty field, check that the document shows a value is there; when it is simply missing, empty is the right answer.
    #   Bad practice: asking Claude again about every empty field: for a value that was never printed, the only new answer it can give is a made-up one.
    #
    #   So an empty field becomes an error only when the document points to a value for it; everywhere else empty is the right answer: check(record, text) does this first.
    # empty(record) lists the fields with no value; evidence(field, record, text) keeps those the document points to, and says why.
    found = [Found("overlooked", field, f"{field} is {'empty' if field == 'lines' else 'null'}, but {why}")
             for field in empty(record) if (why := evidence(field, record, text))]

    # The other way round: a value the document doesn't have
    # was misread, made up, or changed to end an error.
    found += [Found("not_printed", field, f"{field}: {value} is not in the document") for field, value in unprinted(record, text)]

    # Step 2: Catch semantic validation errors by holding the record's values against each other.
    #
    #   Tool use eliminates schema syntax errors: every value has the right type. But semantic validation errors remain, like an invoice dated after the day it is due, or a total that isn't the sum of its lines. A schema looks at one value at a time, so it can't see them.
    #
    #   Good practice: check Claude's record in code by comparing its values with each other (dates, sums), and name both values in every finding.
    #   Bad practice: stopping at schema validation, or reporting only "invalid record": a due date before the invoice date passes, or Claude can't tell what to fix.
    #
    #   So code compares the values, and each finding names both of them, never just "invalid record": check(record, text) returns the Found list.
    # dates_disagree(record) finds an invoice written after its due date, like NL-0912 read as April 3 from 04.03.2026.
    if why := dates_disagree(record):
        found.append(Found("date_order", "invoice_date", f"invoice_date and due_date can't both be right: {why}"))
    # sums_disagree(record) holds stated_total against the lines added up; unread(record, text) adds the amounts the record left out.
    if why := sums_disagree(record):
        rest = unread(record, text)
        found.append(Found("sum_differs", "stated_total", f"the amounts can't all be right: {why}"
                           + (f". Not in the record: {listed(rest)}" if rest else "")))
    return found


def empty(record: dict) -> list[str]:
    """The fields without a value. "lines" counts as empty when no line has an amount."""
    fields = [f for f in (*NEEDED, *NAMED_BY) if record[f] is None or not str(record[f]).strip()]
    return fields + ([] if priced(record) else ["lines"])


def evidence(field: str, record: dict, text: str) -> str:
    """Why this value should be in the document, or "" when nothing there points to it."""
    if field in NEEDED:
        return "every invoice has one"
    if field == "lines":
        return f"the document also has {listed(rest)}" if (rest := unread(record, text)) else ""
    line = next((line for line in text.splitlines() if re.search(NAMED_BY[field], line, re.I)), "")
    return f'the document says "{" ".join(line.split())}"' if line else ""


def dates_disagree(record: dict) -> str:
    written, due = ((record[field] or "").strip() for field in ("invoice_date", "due_date"))
    return f"written {written}, due {due}" if written and due and written > due else ""


def sums_disagree(record: dict) -> str:
    """The rule of Task 4.3. Without line amounts the total has nothing to be compared with, only a deposit."""
    whole = with_sum(record | {"lines": priced(record)})
    return disagrees(whole if priced(record) else whole | {"calculated_total": record["stated_total"]})


def priced(record: dict) -> list[dict]:
    return [line for line in record["lines"] if line["amount"] is not None]


def unprinted(record: dict, text: str) -> list[tuple[str, str]]:
    """(field, value) for every value that is not in the document. A date must be there as a day and a month."""
    squash = lambda value: "".join(value.split()).casefold()
    texts = ("supplier", "invoice_number", "po_number", "tax_id", "invoice_date", "due_date")
    given = {f: record[f] for f in texts if f not in empty(record)}
    found = [(f, value) for f, value in given.items() if not f.endswith("_date") and squash(value) not in squash(text)]
    days, years = days_in(text), re.findall(r"\b20\d\d\b", text)
    for field in ("invoice_date", "due_date"):
        if value := given.get(field):
            wrong_year = field == "invoice_date" and years and value[:4] not in years  # a due date can be without a year
            if wrong_year or tuple(map(int, re.findall(r"\d+", value)[1:])) not in days:
                found.append((field, value))
    amounts = [(f, record[f]) for f in ("stated_total", "already_paid")] + [("lines", line["amount"]) for line in record["lines"]]
    return found + [(field, f"{amount:.2f}") for field, amount in amounts if amount and round(abs(amount), 2) not in amounts_in(text)]


def unread(record: dict, text: str) -> list[float]:
    """The amounts that the document prints and the record doesn't have."""
    have = [record["stated_total"], record["already_paid"], *(line[f] for line in record["lines"] for f in ("price", "amount"))]
    return [a for a in amounts_in(text) if a not in {round(abs(h), 2) for h in have if h is not None}]


def listed(amounts: list[float]) -> str:
    return ", ".join(f"{amount:.2f}" for amount in amounts)


def amounts_in(text: str) -> list[float]:
    """Every amount in the document, in its order: $133, 1,250.00 and 1.250,00, but not 04.03.2026."""
    found = []
    for token in re.findall(r"\$ ?(\d[\d.,]*)|(?<![\d.,])(\d[\d.,]*[.,]\d\d)(?![\d.,]*\d)", text):
        whole, cents = re.fullmatch(r"(.*?)(?:[.,](\d\d))?", "".join(token).rstrip(".,")).groups()
        found.append(float(f"{re.sub(r'[.,]', '', whole)}.{cents or '00'}"))
    return list(dict.fromkeys(found))


def days_in(text: str) -> set[tuple[int, int]]:
    """(month, day) of every date in the document. 04.03. can be read in two ways, so both are here."""
    days = {(int(m), int(d)) for m, d in re.findall(r"\b\d{4}-(\d\d)-(\d\d)\b", text)}
    for a, b in re.findall(r"\b(\d\d?)[./](\d\d?)[./]\d\d", text):
        days |= {(int(a), int(b)), (int(b), int(a))}
    named = rf"({'|'.join(MONTHS)})[a-z]*\.?"
    pairs = re.findall(rf"\b{named} (\d\d?)\b", text, re.I) + [(m, d) for d, m in re.findall(rf"\b(\d\d?)\.? {named}", text, re.I)]
    return {(m, d) for m, d in days if m <= 12} | {(MONTHS.index(m.lower()) + 1, int(d)) for m, d in pairs}
