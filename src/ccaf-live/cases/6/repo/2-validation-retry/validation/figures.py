"""
The checks a schema can't do: is each figure in the report, and do
the three belong together?

check() sorts what is wrong into two lists: the next step differs.
  - A misread figure can be read again.
  - A figure that the report doesn't give can't.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from schemas.financial_tool import FIGURES, schema_errors

# The words a report uses for each figure.
# With another word, code finds no line for it; in doubt a person looks.
LABELS = {
    "totalRevenue": re.compile(r"\b(revenues?|sales|turnover)\b", re.I),
    "totalExpenses": re.compile(r"\b(expenses?|costs?)\b", re.I),
    "netIncome": re.compile(r"\bnet (income|profit|earnings|loss)\b", re.I),
}
TIMES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000, "k": 1_000, "m": 1_000_000, "bn": 1_000_000_000}
AMOUNT = re.compile(rf"(\$\s?\(?)?(\d{{1,3}}(?:,\d{{3}})+|\d+)((?:\.\d+)?)(?:\s?({'|'.join(TIMES)})\b)?", re.I)


@dataclass
class Findings:
    """What is wrong with one record. Both lists empty: the record passed."""
    fixable: list[str] = field(default_factory=list)  # misread, or in the wrong format: Claude can look again
    absent: list[str] = field(default_factory=list)  # not in the report: asking again can't help


def money(value: float) -> str:
    return f"{value:,.0f}" if value == round(value) else f"{value:,.2f}"


def unit_of(report: str) -> int:
    """1 for a report in dollars, 1,000 when it says "in thousands" or "$000", 1,000,000 when it says "in millions"."""
    if re.search(r"\bmillions\b", report, re.I):
        return 1_000_000
    return 1_000 if re.search(r"\bthousands\b|(?<![\d,.])000s?\b", report, re.I) else 1


def amounts(text: str, unit: int) -> dict[float, float]:
    """{amount in dollars: what its last printed digit is worth}. "$4.1 million" is {4100000: 100000}. An amount has a $
    sign, a thousands comma or a word like million, so "2025" and "14 November" are none."""
    found = {}
    for dollar, digits, cents, word in AMOUNT.findall(text):
        if dollar or "," in digits or word:
            scale = TIMES.get(word.lower(), unit)
            found[round(float(digits.replace(",", "") + cents) * scale, 2)] = scale / 10 ** len(cents[1:])
    return found


def lines_with(name: str, report: str) -> list[str]:
    """The lines of the report that name this figure and print an amount."""
    return [line.strip() for line in report.splitlines() if LABELS[name].search(line) and amounts(line, 1)]


# We define check(): it compares one record with the report it came from and returns what is wrong as Findings (-> Findings).
def check(record: dict, report: str) -> Findings:
    # schema_errors() lists what the schema refuses (a missing field, or text for a number); those go into fixable.
    found = Findings(fixable=schema_errors(record))

    # With a schema error there is nothing to add up yet, so we return the findings now.
    if found.fixable:
        return found

    #   Good practice: check in code that each figure the model extracted is printed in the source and that the figures add up, and name the exact mismatch, so a retry knows what to fix.

    #   Bad practice: checking only types and fields: a subtotal or last year's figure passes as the total, and an error that says only "invalid" gives a retry nothing to go on.

    # Step 3:

    # unit_of() says what the report's numbers are worth (1, 1,000 or 1,000,000 dollars); last_digit starts at 0.0.
    unit, last_digit = unit_of(report), 0.0

    # We check each of the three FIGURES in turn.
    for name in FIGURES:
        # We take the record's value, and lines_with(name, report): the lines that name the figure and print an amount.
        value, lines = record[name], lines_with(name, report)

        # amounts() reads every amount on those lines (or in the whole report when there are none), in dollars, with what its last digit is worth.
        printed = amounts("\n".join(lines) or report, unit)

        # A figure printed there is fine; last_digit keeps the largest worth of a last printed digit, the rounding the sum may allow (max).
        if value is not None and round(abs(value), 2) in printed:
            last_digit = max(last_digit, printed[round(abs(value), 2)])

        # No line names the figure with an amount, and its value isn't printed anywhere: it goes to absent, since no second look can find it.
        elif not lines:
            found.absent.append(f"{name}: " + ("no figure for it" if value is None else f"{money(value)} is not") + " in the report")

        # null although a line prints an amount for it: a misread, so it goes to fixable.
        elif value is None:
            found.fixable.append(f"{name} is null, but the report has a line with an amount for it")

        # A value that isn't on its line is a misread too, so it goes to fixable with the value written by money().
        else:
            found.fixable.append(f"{name}: {money(value)} is not printed on the report's line for it")

    # We take the three figures out of the record, in the order of FIGURES.
    revenue, expenses, net_income = (record[name] for name in FIGURES)

    # Then the sum: with no null, revenue minus expenses must be the net income within last_digit, and the message names the figures, not just "invalid".
    if None not in (revenue, expenses, net_income) and round(abs(net_income - (revenue - expenses)), 2) > last_digit:
        found.fixable.append(f"totalRevenue - totalExpenses = {money(revenue - expenses)}, but netIncome is {money(net_income)}")

    # We return the findings: both lists empty means the record passed.
    return found
