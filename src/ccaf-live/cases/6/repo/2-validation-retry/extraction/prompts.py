"""
C6.2 · The words Claude gets: the job, the first request, and the error feedback of a retry

feedback() fills the case study's error feedback template: what is wrong, the lines of the report around it, and the
request to correct it. It also says what NOT to do, because an error like "the sum is 2,000,000" is easy to silence by
writing 2,000,000.
"""

from __future__ import annotations

from schemas.financial_tool import FIGURES, TOOL
from validation.figures import lines_with

SYSTEM = f"""You extract three figures from financial reports: total revenue, total expenses and net income.

- Record what the report prints for its own period. Figures of an earlier period are there only for comparison.
- Give every amount in dollars. In a report "in thousands", 1,250 is 1250000.
- A figure that the report doesn't give is null. Don't work it out and don't guess it.
- calculatedTotal is your own sum. When it differs from the printed net income, read the three lines again before you
  answer. If the report really prints them like that, record them as printed and name the conflict in flags.
- A record that fails a check comes back as an error. Read the report again and record what it prints. Never change a
  figure to make the sum work.

Every reply is one call of the {TOOL['name']} tool, without text."""

AGAIN = f"Your last reply had no usable record. Call the {TOOL['name']} tool now."


def first_request(report: str) -> str:
    return f"<report>\n{report}\n</report>\nExtract the figures of this report by calling the {TOOL['name']} tool."


def lines_to_read(report: str) -> list[str]:
    """The report's lines for the three figures, each once. All three, because any of them can be the misread one."""
    return list(dict.fromkeys(line for name in FIGURES for line in lines_with(name, report)))


def feedback(problems: list[str], report: str) -> str:
    """The error of a failed record, in words Claude can act on."""
    return ("This record failed our checks and was not saved.\n\nWhat is wrong:\n"
            + "\n".join(f"- {problem}" for problem in problems)
            + "\n\nLines of the report to read again:\n" + "\n".join(lines_to_read(report))
            + f"\n\nRead the report again, correct what was misread and call {TOOL['name']} with the whole record. If the "
              "report really prints these figures, send them unchanged and name the conflict in flags.")
