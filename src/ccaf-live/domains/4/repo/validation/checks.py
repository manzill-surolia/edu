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

# Names for the types below, from the inside out.
# A field and a value of it, as text: ("lines", "750.00")
FieldValue = tuple[str, str]

# Several of these pairs, in a list.
FieldValues = list[FieldValue]

# A day of the year as (month, day): (3, 18) is March 18.
Day = tuple[int, int]

# Several days in a set: each one is in it once.
Days = set[Day]


class Found(NamedTuple):
    pattern: str  # overlooked, not_printed, date_order, sum_differs or no_such_id
    field: str
    says: str


# check(): finds what is wrong with the record of an invoice.
#   def check(...)  makes a function with this name
#   record: dict    input: the record that the model filled in
#   text: str       input: the text of the document it was read from
#   -> list[Found]  returns the findings; [] says that it passed
def check(record: dict, text: str) -> list[Found]:
    # A paper that is not an invoice (casefold() ignores capitals) gets no checks: other papers go to a person anyway.
    if record["kind"].casefold() != "invoice":
        return []

    #   Good practice: before retrying on an empty field, check that the document shows a value is there; when it is simply missing, empty is the right answer.

    #   Bad practice: asking the model again about every empty field: for a value that was never printed, the only new answer it can give is a made-up one.

    # Step 3:

    # We start an empty list for the findings. An empty field is "overlooked" when a value should be there: always for a needed field, else only with a sign in the document.
    found = []

    # We go through the fields without a value, which empty(record) lists: "po_number", "lines".
    for field in empty(record):
        # evidence() says why a value should be there: "every invoice has one", or what the document says; "" when the document shows nothing.
        why = evidence(field, record, text)

        # If why is "", the document shows no value, so the empty field is right: we go on to the next field (continue).
        if not why:
            continue

        # If the field is lines, a list, we call it "empty" in the sentence.
        if field == "lines":
            missing = "empty"
        else:
            # If not, the field holds one value, and we call it "null".
            missing = "null"

        # We append an "overlooked" finding: the pattern, the field, and an f-string: "lines is empty, but the document also has 85.00, 36.00, 12.00".
        #   Found("overlooked", ...)  one finding: pattern, field, sentence
        #   found.append(...)         adds it to the list
        found.append(Found("overlooked", field, f"{field} is {missing}, but {why}"))

    # The other way round: a value that the document doesn't have was misread or made up.
    #   unprinted(record, text)     pairs: a field, and a value of it that
    #                               the document doesn't have
    #   for field, value in ...     takes each pair apart into two names
    #   Found("not_printed", ...)   one finding for each pair
    #   f"{field}: {value} is ..."  "lines: 750.00 is not in the document"
    #   found += [...]              adds these findings to the list
    found += [Found("not_printed", field, f"{field}: {value} is not in the document") for field, value in unprinted(record, text)]

    #   Good practice: check the model's record in code by comparing its values with each other (dates, sums), and name both values in every finding.

    #   Bad practice: stopping at schema validation, or reporting only "invalid record": a due date before the invoice date passes, or the model can't tell what to fix.

    # Step 2:

    # An invoice can't be due before the day it was written: dates_disagree() gives both dates as a text, or "" when nothing is wrong with them.
    why = dates_disagree(record)

    # If there is such a text, we append a "date_order" finding that names both dates.
    #   found.append(Found(...))  adds a "date_order" finding to the list
    #   f"...: {why}"             the sentence ends with "written
    #                             2026-04-03, due 2026-03-18"
    if why:
        found.append(Found("date_order", "invoice_date", f"invoice_date and due_date can't both be right: {why}"))

    # The total must be the sum of the lines: sums_disagree() says why the amounts can't all be right ("total $421.00, lines $412.00"), or "".
    why = sums_disagree(record)

    # If the sums agree, there is nothing more to find, so we return every finding now; an empty list means the record passed.
    if not why:
        return found

    # unread(record, text) finds the amounts the document prints and the record left out.
    rest = unread(record, text)

    # We start the sentence with an f-string that ends with both sums: "the amounts can't all be right: total $421.00, lines $412.00".
    says = f"the amounts can't all be right: {why}"

    # If rest has amounts in it, we name them in not_in_record with an f-string; listed(rest) gives them as one text: ". Not in the record: 85.00, 36.00".
    if rest:
        not_in_record = f". Not in the record: {listed(rest)}"
    else:
        # If not, there is nothing more to say, and not_in_record is an empty text.
        not_in_record = ""

    # We append a "sum_differs" finding: its sentence is says, and after it (+) not_in_record.
    #   Found("sum_differs", ...)  one finding: pattern, field, sentence
    #   found.append(...)          adds it to the list
    found.append(Found("sum_differs", "stated_total", says + not_in_record))

    # We return every finding.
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


def unprinted(record: dict, text: str) -> FieldValues:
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


def days_in(text: str) -> Days:
    """(month, day) of every date in the document. 04.03. can be read in two ways, so both are here."""
    days = {(int(m), int(d)) for m, d in re.findall(r"\b\d{4}-(\d\d)-(\d\d)\b", text)}
    for a, b in re.findall(r"\b(\d\d?)[./](\d\d?)[./]\d\d", text):
        days |= {(int(a), int(b)), (int(b), int(a))}
    named = rf"({'|'.join(MONTHS)})[a-z]*\.?"
    pairs = re.findall(rf"\b{named} (\d\d?)\b", text, re.I) + [(m, d) for d, m in re.findall(rf"\b(\d\d?)\.? {named}", text, re.I)]
    return {(m, d) for m, d in days if m <= 12} | {(MONTHS.index(m.lower()) + 1, int(d)) for m, d in pairs}
