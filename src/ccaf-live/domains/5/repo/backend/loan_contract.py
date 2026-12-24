"""
The contract of Elena Marsh's loan LN-88: six pages, 30 numbered clauses.

The clause numbers run on from page to page, so a clause number does not tell the page. page() returns one page as text.
"""

from __future__ import annotations

import re

LOAN = "LN-88"

_PAGES = [
    """1. Parties. This contract is between Reedmoor Bank ("the bank") and Elena Marsh ("the customer"). It replaces every earlier offer for this loan, also those made by phone.
2. Amount. The bank lends the customer $18,000.00. The money goes to account A-3310 within three business days after both sides have signed.
3. Purpose. The loan is for the renovation of a home. The bank may ask for invoices until twelve months after the money was paid out.
4. Set-up fee. The bank keeps 1% of the amount, $180.00, when it pays out the loan. The fee is not returned if the loan is repaid early.
5. Term. The loan runs for 60 months. The first month is the one after the money was paid out.""",
    """6. Repayment. The customer pays 60 equal instalments. Each one covers the interest of the month first, and then a part of the amount.
7. Day of payment. The instalment leaves the account on the first business day of the month. The customer can move this day once a year.
8. Rate. The yearly rate is 7.9% and stays the same for the whole term, unless a clause of this contract says otherwise.
9. Salary discount. The rate is lowered by 1.0 point, to 6.9%, while a salary of at least $2,000.00 arrives on account A-3310 every month.
10. Statement. Once a year the bank sends a list of all payments, with the part that went to interest and the part that went to the amount.""",
    """11. Extra payments. The customer can pay more than the instalment at any time. The bank counts the extra money towards the last instalments.
12. Break. After twelve instalments paid on time, the customer can skip one a year. The term then gets one month longer.
13. Cost of a break. The interest of a skipped month is added to the amount that is still owed, and it bears interest from then on.
14. Change of address. The customer tells the bank about a new address within 30 days. Letters to the last known address count as received.
15. Change of account. If the customer moves the salary to another bank, the instalment can still be paid from there by direct debit.""",
    """16. Late payment. If an instalment is more than ten days late, the bank charges $30.00 and sends a reminder by letter.
17. Second reminder. If the instalment is still missing after 30 days, the bank calls the customer to agree on a plan.
18. End of the discount. The discount ends after a calendar month without a salary, and the rate goes back up by 1.0 point from the next instalment.
19. Discount again. The discount comes back when a salary has arrived in three months in a row. The customer does not have to ask for it.
20. Hardship. A customer who loses a job or falls ill can ask for lower instalments for up to six months. The bank answers within ten days.""",
    """21. Insurance. The customer may take out a payment insurance with any insurer. The bank does not ask for one, and it sells none.
22. Joint loan. A second person can join the contract later. Both then owe the whole amount, and both must sign.
23. Early repayment. The customer can repay the whole loan early. In the first 36 months the bank then charges 1% of the amount still owed.
24. Transfer. The bank may pass the loan on to another bank only if every clause of this contract stays as it is.
25. Data. The bank reports the loan and late payments of more than 60 days to a credit bureau. It passes on nothing else.""",
    """26. Paper letters. Online letters are free. For letters on paper the bank charges $4.00 a month.
27. Complaints. The bank answers a complaint within 15 business days. If the customer disagrees, an independent office decides, free of charge.
28. Ending the contract. The bank can end the contract if two instalments in a row are missing and the customer has not answered a letter for 30 days.
29. Changes. A change of this contract is valid only in writing and with both signatures.
30. Copies. Each side gets one signed copy. The bank keeps its copy for ten years after the last instalment.""",
]
PAGES = range(1, len(_PAGES) + 1)


def page(number: int) -> str:
    return f"PAGE {number} OF {len(_PAGES)} · Loan contract {LOAN}\n\n{_PAGES[number - 1]}"


def page_of(clause: int) -> int | None:
    """The page where a clause really stands, for the checks."""
    return next((n for n in PAGES if re.search(rf"^{clause}\. ", _PAGES[n - 1], re.MULTILINE)), None)
