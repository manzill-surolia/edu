"""
What Oakrow's developers decided about the lines that a review commented on: a problem or not, and how serious.

They read the eight pull requests themselves and talked about every comment. Without this list nobody could say whether
fewer comments are better: they could just as well mean that problems were missed. `categories` holds each name under
which a finding counts as this problem. A line that isn't here has not been decided on.
"""

from __future__ import annotations


def problem(what: str, file: str, lines: list[int], categories: list[str], level: str) -> dict:
    return {"problem": what, "file": file, "lines": lines, "categories": categories, "level": level}


def fine(why: str, file: str, lines: list[int]) -> dict:
    """Somebody dismissed a comment on these lines, and this is the reason."""
    return {"problem": None, "file": file, "lines": lines, "why": why}


DECISIONS = {
    "PR-61": [
        problem("the last invoice is never paid", "paydesk/pay_run.py", [7, 8], ["logic"], "high"),
        problem("a credit note vanishes without a word", "paydesk/pay_run.py", [11, 12, 13], ["error_handling", "logic"], "high"),
        fine("only a name", "paydesk/pay_run.py", [6, 7, 8]),
    ],
    "PR-62": [
        problem("the name becomes part of the SQL text", "paydesk/supplier_search.py", [10], ["security"], "high"),
        problem("the database is never closed", "paydesk/supplier_search.py", [9, 12], ["resource"], "medium"),
        fine("only the order of the imports", "paydesk/supplier_search.py", [1, 2, 3]),
        fine("the name of the function says it", "paydesk/supplier_search.py", [8]),
    ],
    "PR-63": [
        problem("the note leaves 3 days late", "paydesk/payment_note.py", [8, 11], ["logic", "comments"], "medium"),
        problem("no email address, no note, no word", "paydesk/payment_note.py", [12, 13], ["error_handling", "logic"], "medium"),
        fine("clumsy, but not wrong", "paydesk/payment_note.py", [9]),
    ],
    "PR-64": [
        problem("account numbers lie in exports/ as plain text", "docs/security.md", [8], ["security"], "high"),
        fine("this protects us", "docs/security.md", [6]),
        fine("advice for new developers", "docs/security.md", [7]),
    ],
    "PR-65": [
        problem("payment notes are missing from the chart", "paydesk/usage.py", [2, 7, 8], ["error_handling", "logic"], "low"),
        fine("we don't use type hints", "paydesk/usage.py", [6, 11]),
        fine("only shown, never added up", "paydesk/usage.py", [12]),
    ],
    "PR-66": [
        fine("only a name", "paydesk/open_list.py", [5, 6]),
    ],
    "PR-67": [
        fine("its callers deal with the error", "paydesk/balance.py", [5, 6]),
        fine("the morning report tells the office", "paydesk/balance.py", [9, 10]),
        problem("no evening check, and nobody knows", "paydesk/balance.py", [20, 22, 23], ["error_handling", "logic"], "medium"),
        problem("no answer from the bank counts as enough money", "paydesk/balance.py", [28, 29, 30, 31], ["error_handling", "logic"], "high"),
    ],
    "PR-68": [  # five problems inside one file, and two that nobody sees in one file alone
        problem("an invoice abroad without an account vanishes", "paydesk/abroad_file.py", [8, 9], ["error_handling", "logic", "uneven_errors"], "high"),
        problem("the seventh day is missing from the mail", "paydesk/due_mail.py", [6, 7], ["logic"], "medium"),
        problem("a cent gets lost", "paydesk/money.py", [5], ["logic"], "high"),
        problem("a refused refund is shown as paid", "paydesk/refund.py", [11, 12, 13], ["error_handling", "logic", "uneven_errors"], "high"),
        problem("an invoice without an account vanishes", "paydesk/transfer_file.py", [8, 9], ["error_handling", "logic", "uneven_errors"], "high"),
        problem("a large refund needs no second person", "paydesk/refund.py", [6, 7], ["contract", "logic"], "high"),
        problem("an invoice is paid twice", "paydesk/quick_pay.py", [6, 7, 11, 12], ["shared_state", "logic"], "high"),
        fine("window.py catches it and tells the clerk", "paydesk/quick_pay.py", [6, 11]),
        fine("only shown, never added up", "paydesk/money.py", [9]),
    ],
}
