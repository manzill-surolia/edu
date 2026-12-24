"""The tests that billing has already: the everyday case of each function."""

import unittest
from decimal import Decimal

from billing.journal import book
from billing.login import login
from billing.payments import pay
from billing.refunds import refund
from billing.reports import orders_of_day
from billing.tests.fixtures import create_invoice, create_order, create_user


class Everyday(unittest.TestCase):
    def test_right_password_gives_a_token(self):
        self.assertEqual(login(create_user(), "right-password"), "token-ada@example.com")

    def test_wrong_password_gives_none(self):
        self.assertIsNone(login(create_user(), "guess"))

    def test_half_of_an_invoice_goes_back(self):
        self.assertEqual(refund(create_invoice(), "0.5"), Decimal("50.00"))

    def test_a_payment_marks_the_invoice_as_paid(self):
        invoice = create_invoice()
        pay(invoice, "100.00")
        self.assertEqual(invoice.status, "paid")

    def test_the_report_lists_the_orders_of_the_day(self):
        monday, tuesday = create_order("2025-01-13T12:00:00+00:00"), create_order("2025-01-14T12:00:00+00:00")
        self.assertEqual(orders_of_day([monday, tuesday], "2025-01-14"), [tuesday])

    def test_an_invoice_is_booked_as_a_sale(self):
        self.assertEqual(book(create_invoice())["type"], "sale")


if __name__ == "__main__":
    unittest.main()
