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


def check(record: dict, report: str) -> Findings:
    """Compare one record with the report it came from."""
    found = Findings(fixable=schema_errors(record))
    if found.fixable:  # a missing field, or text for a number: nothing to add up yet
        return found

    # Step 3: Validate that extracted financial figures are internally consistent, and name the exact error.
    #
    #   A schema sees only shapes, so it can't tell that FR-101's net income of 1,500,000 is the year before's, or that FR-102's 7,900 is product revenue, a subtotal: semantic validation finds each figure on its line of the report and checks the sum.
    #
    #   Good practice: check in code that each figure Claude extracted is printed in the source and that the figures add up, and name the exact mismatch, so a retry knows what to fix.
    #   Bad practice: checking only types and fields: a subtotal or last year's figure passes as the total, and an error that says only "invalid" gives a retry nothing to go on.
    #
    #   The problems go into two lists, because the next step differs: check(record, report) returns Findings, with fixable for a misread figure and absent for one the report doesn't give.
    # unit_of(report) reads "in thousands" or "in millions", so FR-102's 2,315 is compared as 2,315,000 dollars.
    unit, last_digit = unit_of(report), 0.0
    for name in FIGURES:
        # lines_with(name, report) finds the lines that name the figure and print an amount; with none, the whole report is searched.
        value, lines = record[name], lines_with(name, report)
        printed = amounts("\n".join(lines) or report, unit)
        # A figure printed there is fine; last_digit keeps what its last printed digit is worth, the rounding the sum may allow.
        if value is not None and round(abs(value), 2) in printed:
            last_digit = max(last_digit, printed[round(abs(value), 2)])
        # No line names the figure with an amount, and its value isn't printed anywhere: it goes to absent, since no second look can find it.
        elif not lines:
            found.absent.append(f"{name}: " + ("no figure for it" if value is None else f"{money(value)} is not") + " in the report")
        # null although a line prints an amount for it, or a value that isn't on its line: a misread, so it goes to fixable.
        elif value is None:
            found.fixable.append(f"{name} is null, but the report has a line with an amount for it")
        else:
            found.fixable.append(f"{name}: {money(value)} is not printed on the report's line for it")
    # Then the sum: revenue minus expenses must be the net income, and the message names the figures, not just "invalid".
    revenue, expenses, net_income = (record[name] for name in FIGURES)
    if None not in (revenue, expenses, net_income) and round(abs(net_income - (revenue - expenses)), 2) > last_digit:
        found.fixable.append(f"totalRevenue - totalExpenses = {money(revenue - expenses)}, but netIncome is {money(net_income)}")
    return found
