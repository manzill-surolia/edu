"""Run with pytest, not with this project's unittest: python -m pytest src/api"""

from datetime import date

import pytest

from src.api.refunds.check import refund_problem

GIFT_CARD = {"customer_id": "C-104", "company_id": None, "paid_on": "2026-12-01", "net": "25.00", "tax_rate": "0", "amount": "25.00"}


@pytest.mark.parametrize("change, problem", [
    ({}, None),
    ({"customer_id": ""}, "no_customer"),
    ({"paid_on": "2026-02-30"}, "bad_date"),
    ({"paid_on": "2026-12-16"}, "bad_date"),
    ({"amount": "30.00"}, "wrong_amount"),
])
def test_a_refund_goes_out_or_has_one_word_for_what_is_wrong(change, problem):
    assert refund_problem(GIFT_CARD | change, today=date(2026, 12, 15)) == problem
