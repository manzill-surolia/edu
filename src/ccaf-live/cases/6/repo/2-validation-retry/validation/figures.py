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


# check(): compares one record with the report it came from, and sorts what is wrong into two lists.
#   def check(...)  makes a function with this name; extract_with_retry()
#                   and one_try() in extraction/pipeline.py run it
#   record: dict    input: the call's input, {"totalRevenue": 5000000,
#                   "totalExpenses": 3000000, "netIncome": 1500000, ...}
#   report: str     input: the report's text, "Harbor Lane Foods Inc. ..."
#   -> Findings     returns Findings: fixable (a second look can help) and
#                   absent (not in the report); both empty: it passed
def check(record: dict, report: str) -> Findings:
    # schema_errors() lists what the schema refuses (a missing field, or text for a number); those go into fixable.
    #   Findings(fixable=...)  new Findings, with that list as fixable
    #   schema_errors(record)  [] when the record fits the schema
    found = Findings(fixable=schema_errors(record))

    # With a schema error there is nothing to add up yet, so we return the findings now.
    if found.fixable:
        return found

    #   Good practice: check in code that each figure the model extracted is printed in the source and that the figures add up, and name the exact mismatch, so a retry knows what to fix.

    #   Bad practice: checking only types and fields: a subtotal or last year's figure passes as the total, and an error that says only "invalid" gives a retry nothing to go on.

    # Step 3:

    # unit_of() says what the report's numbers are worth: 1, 1,000 or 1,000,000 dollars.
    unit = unit_of(report)

    # last_digit, the rounding the sum may allow, starts at 0.0.
    last_digit = 0.0

    # We check each of the three FIGURES in turn.
    for name in FIGURES:
        # We take the record's value for this figure: 1500000, or None for null.
        value = record[name]

        # lines_with(name, report) gives the lines that name the figure and print an amount.
        lines = lines_with(name, report)

        # We look on those lines, joined one under another, or in the whole report when there are none.
        #   "\n".join(lines)  the lines as one text, one under another
        #   ... or report     the whole report when that text is ""
        where_to_look = "\n".join(lines) or report

        # amounts() reads every amount there, in dollars, with what its last digit is worth: {5000000.0: 1.0, ...}.
        printed = amounts(where_to_look, unit)

        # If the value is printed there, the figure is fine.
        #   value is not None     the record gives a number for it
        #   round(abs(value), 2)  that number without its sign, to the cent
        #   ... in printed        True when it is one of the printed amounts
        if value is not None and round(abs(value), 2) in printed:
            # We take the value without its minus sign (abs), since a loss is printed without one.
            amount = abs(value)

            # We round it to the cent (round(..., 2)), as amounts() rounds the printed ones.
            amount_in_cents = round(amount, 2)

            # We look up what the last printed digit of that amount is worth: 1.0 for $5,000,000, 1000.0 for 8,417 in thousands.
            digit_worth = printed[amount_in_cents]

            # last_digit keeps the largest worth so far (max), the rounding the sum may allow.
            last_digit = max(last_digit, digit_worth)

        # No line names the figure with an amount, and its value isn't printed anywhere: no second look can find it.
        elif not lines:
            # If the record has null for it, we say the report gives no figure.
            if value is None:
                what_is_missing = "no figure for it"
            else:
                # If not, we name the value the model gave, written by money(): "1,500,000 is not".
                what_is_missing = f"{money(value)} is not"

            # It goes to absent, since asking again can't find it: "netIncome: no figure for it in the report".
            found.absent.append(f"{name}: " + what_is_missing + " in the report")

        # null although a line prints an amount for it: a misread, so it goes to fixable.
        elif value is None:
            found.fixable.append(f"{name} is null, but the report has a line with an amount for it")

        # A value that isn't on its line is a misread too, so it goes to fixable with the value written by money().
        else:
            found.fixable.append(f"{name}: {money(value)} is not printed on the report's line for it")

    # We take the first of the three FIGURES out of the record: total revenue.
    revenue = record[FIGURES[0]]

    # Then the second: total expenses.
    expenses = record[FIGURES[1]]

    # Then the third: net income.
    net_income = record[FIGURES[2]]

    # With a null among the three there is no sum to check, so we return the findings now.
    if None in (revenue, expenses, net_income):
        return found

    # We work out how far the net income is from revenue minus expenses: 1500000 - 2000000 is -500000.
    difference = net_income - (revenue - expenses)

    # We take that distance without its sign (abs) and round it to the cent: 500000.0.
    gap = round(abs(difference), 2)

    # The sum must hold within last_digit; if not, the message names the figures, not just "invalid".
    #   money(revenue - expenses)  the sum, written "2,000,000"
    #   money(net_income)          the record's net income, "1,500,000"
    if gap > last_digit:
        found.fixable.append(f"totalRevenue - totalExpenses = {money(revenue - expenses)}, but netIncome is {money(net_income)}")

    # We return the findings: both lists empty means the record passed.
    return found
