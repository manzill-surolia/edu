"""
Pretend loan forms as they reach the bank: online, printed or handwritten. Everything is made up.

Paper goes through a scanner that turns it into text. It misreads some handwritten digits and gives no sign of it, so the
text looks as good as any other. on_paper() is what the customer has really written. Only a person (or a check that stands in
for one) may use it, and no request holds it.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

DAY = {"online": 380, "printed": 90, "handwritten": 30}  # the forms of one day: 500
FIRST = ("Maya", "Owen", "Lucia", "Henry", "Priya", "Jonas", "Clara", "Isaac", "Nadia", "Peter", "Ruth")
LAST = ("Miller", "Achterberg", "Lopez", "Harris", "Nwachukwu", "Turner", "Clark", "Szczepaniak", "Wright", "Baker", "Okonkwo-Hale",
        "Young", "Thorvaldsen", "Foster")
MISREAD = {"1": "7", "3": "8", "4": "9", "5": "6"}  # what the scanner makes of a badly written digit
ONES = ("", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
        "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")

LABELLED, TODAY = 1101, 2501  # the numbers of the first forms
PAPERS: dict[str, dict] = {}  # form -> field -> what the customer has written


@dataclass(frozen=True)
class Form:
    form_id: str
    kind: str  # the bank knows it from the way the form came in. Nobody has to guess it from the text
    text: str  # all that Claude gets


def on_paper(form_id: str, field: str):
    """What a person sees who takes the form out and looks."""
    return PAPERS[form_id][field]


def number(form_id: str, what: str, below: int) -> int:
    """A fixed number for this form that looks like chance, so that every run is the same."""
    return zlib.crc32(f"{form_id} {what}".encode()) % below


def in_words(amount: int) -> str:
    """Whole hundreds below 100,000, as people write an amount out."""
    thousands, hundreds = divmod(amount // 100, 10)
    big = ONES[thousands] if thousands < 20 else "-".join(filter(None, (TENS[thousands // 10], ONES[thousands % 10])))
    return " ".join(filter(None, (big and f"{big} thousand", ONES[hundreds] and f"{ONES[hundreds]} hundred")))


def misread(text: str) -> str:
    """The first 1, 3, 4 or 5 becomes another digit. Nothing in the text shows it."""
    at = next((n for n, sign in enumerate(text) if sign in MISREAD), None)
    return text if at is None else text[:at] + MISREAD[text[at]] + text[at + 1:]


def _form(form_id: str, kind: str, new_paper: bool) -> Form:
    def often(what: str, percent: int) -> bool:
        return number(form_id, what, 100) < percent

    name = f"{FIRST[number(form_id, 'first', len(FIRST))]} {LAST[number(form_id, 'last', len(LAST))]}"
    amount, income = 2000 + 100 * number(form_id, "amount", 230), 1500 + 50 * number(form_id, "income", 110)
    year, month = 2001 + number(form_id, "year", 19), 1 + number(form_id, "month", 12)
    PAPERS[form_id] = {"name": name, "amount": amount, "income": income, "since": f"{year}-{month:02d}"}

    lines = {"Name": name, "Amount": f"{amount:,}", "Monthly income": f"{income:,}", "Employed since": f"{month:02d}/{year}"}
    if kind == "online" and often("per year", 4):
        lines["Monthly income"] = f"{income * 12:,} a year"
    if kind == "printed":  # a stain on the paper hides a digit. The scanner writes a "?" there
        for field, at in (("Amount", -3), ("Monthly income", -3), ("Employed since", -2)):
            if often(f"stain {field}", 3):
                lines[field] = lines[field][:at] + "?" + lines[field][at + 1:]
        if often("dust", 2):  # and once in a while it misreads a printed digit as well
            lines["Monthly income"] = misread(lines["Monthly income"])
    if kind == "handwritten":
        # The name has a box for each letter, and so did the date on the old paper form. The numbers stand on a line.
        lines["Name"] = name.upper()
        for field, percent in (("Amount", 16), ("Monthly income", 45), ("Employed since", 80 if new_paper else 0)):
            if often(f"misread {field}", percent):
                start = len(lines[field]) - 1 if field == "Employed since" else 0  # of the date only the last digit
                lines[field] = lines[field][:start] + misread(lines[field][start:])
    lines["Amount"] += f" ({in_words(amount)})"  # the only number that stands on the form twice
    return Form(form_id, kind, "\n".join([f"LOAN FORM {form_id}, {kind}", *(f"{field}: {text}" for field, text in lines.items())]))


def labelled(per_kind: int = 50) -> list[Form]:
    """Forms of last month, the same number of each kind. People have read all of them."""
    kinds = [*DAY]
    return [_form(f"F-{LABELLED + n}", kinds[n % len(kinds)], new_paper=False) for n in range(per_kind * len(kinds))]


def one_day(mix: dict[str, int] | None = None) -> list[Form]:
    """Today's forms, all kinds mixed. From today on the paper form is a new one: the date has a line instead of boxes."""
    mix = mix or DAY
    order = sorted(((n + 0.5) / many, kind) for kind, many in mix.items() for n in range(many))
    return [_form(f"F-{TODAY + n}", kind, new_paper=True) for n, (_, kind) in enumerate(order)]
