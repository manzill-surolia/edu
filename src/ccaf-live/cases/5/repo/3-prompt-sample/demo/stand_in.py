"""For refine/loop.py and the tests: a stand-in for Claude, so the project runs without a key.

It is not Claude. It writes the tests that act out the case study, and it reads the request that the code really sent:

  no `create_...` in the standards           it builds its own data
  the name of an existing test is not there  it writes that test again
  no word about the case of this area        it leaves the case out
  the word, but no example                   for refunds and reports: a test with a good name and values that prove nothing

So a line that you take out of .claude/CLAUDE.md is missing in the answers as well."""

import json
import re

from claude_env import reply, text

WORD = {"login": "Limits", "refunds": "Rounding", "payments": "Twice", "reports": "Time zones", "journal": "Negative amounts"}
EXAMPLE = {"refunds": "0.3333", "reports": "T23:30"}  # these two need one

# The everyday tests, in other words: (the existing test, its copy)
EVERYDAY = {
    "login": [("test_right_password_gives_a_token", """
    def test_login_works(self):
        self.assertTrue(login({user}, "right-password"))"""), ("test_wrong_password_gives_none", """
    def test_a_bad_password_fails(self):
        self.assertIsNone(login({user}, "wrong"))""")],
    "refunds": [("test_half_of_an_invoice_goes_back", """
    def test_refund_of_a_quarter(self):
        self.assertEqual(refund({invoice}, "0.25"), Decimal("25.00"))""")],
    "payments": [("test_a_payment_marks_the_invoice_as_paid", """
    def test_pay_sets_the_status(self):
        invoice = {invoice}
        pay(invoice, "100.00")
        self.assertEqual(invoice.status, "paid")""")],
    "reports": [("test_the_report_lists_the_orders_of_the_day", """
    def test_orders_of_a_day(self):
        order = {order}
        self.assertEqual(orders_of_day([order], "2025-01-15"), [order])""")],
    "journal": [("test_an_invoice_is_booked_as_a_sale", """
    def test_a_sale_is_booked(self):
        self.assertEqual(book({invoice})["type"], "sale")""")],
}
NEAR_MISS = {
    "refunds": """
    def test_refunds_are_rounded(self):
        for amount, back in (("10.10", "1.01"), ("20.00", "2.00")):
            self.assertEqual(refund(create_invoice(amount), "0.1"), Decimal(back))""",
    "reports": """
    def test_orders_from_two_time_zones(self):
        orders = [create_order("2025-01-15T12:00:00+00:00"), create_order("2025-01-15T12:00:00-05:00")]
        self.assertEqual(orders_of_day(orders, "2025-01-15"), orders)
        self.assertEqual(orders_of_day(orders, "2025-01-14"), [])""",
}
EDGE = {
    "login": """
    def test_the_account_locks_after_{value}_wrong_tries(self):
        user = create_user()
        for _ in range({value} - 1):
            login(user, "wrong")
        self.assertIsNotNone(login(user, "right-password"))
        login(user, "wrong")
        with self.assertRaises(PermissionError):
            login(user, "right-password")""",
    "refunds": """
    def test_a_third_is_rounded(self):
        self.assertEqual(refund(create_invoice("99.99"), "0.3333"), round(Decimal("33.326667"), {value}))""",
    "payments": """
    def test_a_paid_invoice_takes_no_second_payment(self):
        invoice = create_invoice()
        pay(invoice, "100.00")
        with self.assertRaises(ValueError):
            pay(invoice, "100.00")""",
    "reports": """
    def test_a_late_order_belongs_to_the_day_of_the_office(self):
        order = create_order("2025-01-14T23:30:00{zone}")
        self.assertEqual(orders_of_day([order], "2025-01-15"), [order])
        self.assertEqual(orders_of_day([order], "2025-01-14"), [])""",
    "journal": """
    def test_a_negative_amount_is_booked_as_{value}(self):
        self.assertEqual(book(create_invoice("-50.00"))["type"], "{value}")""",
}
OWN = {"user": 'User("test@example.com", "right-password")', "invoice": 'Invoice("I-9", Decimal("100.00"))',
       "order": 'Order("O-9", Decimal("20.00"), datetime(2025, 1, 15, 12, tzinfo=timezone.utc))'}
FIXTURE = {"user": "create_user()", "invoice": "create_invoice()", "order": "create_order()"}


def stand_in(**request):
    standards, diff = request["system"], request["messages"][0]["content"]
    area = re.search(r"^\+\+\+ b/billing/(\w+)\.py", diff, re.M)[1]
    function = re.search(r"^ def (\w+)", diff, re.M)[1]
    fixtures = "create_invoice(" in standards
    record = {"login": "User", "reports": "Order"}.get(area, "Invoice")

    tests = [copy.format(**(FIXTURE if fixtures else OWN)) for name, copy in EVERYDAY[area] if name not in standards]
    if WORD[area] in standards:
        value = re.search(r"^\+.*(?:>= |share\), |hours=|kind = \")([-+\w]+)", diff, re.M)
        value = value[1] if value else ""
        zone = f"{int(value) - 3:+03d}:00" if area == "reports" else ""  # an office is three hours ahead of this customer
        test = EDGE[area] if EXAMPLE.get(area, "") in standards else NEAR_MISS[area]
        tests.append(test.format(value=value, zone=zone))

    if not tests:
        return reply("end_turn", text(json.dumps({"code": "import unittest  # nothing to test here"})))
    imports = "from billing.tests.fixtures import " + ", ".join(sorted(set(re.findall(r"create_\w+", "".join(tests))))) if fixtures else (
        f"from billing.records import {record}")
    head = "import unittest\n" + ("from datetime import datetime, timezone\n" if "datetime(" in "".join(tests) else "")
    head += "from decimal import Decimal\n" if "Decimal(" in "".join(tests) else ""
    code = f"{head}\nfrom billing.{area} import {function}\n{imports}\n\n\nclass Generated(unittest.TestCase):" + "\n".join(tests) + "\n"
    return reply("end_turn", text(json.dumps({"code": code})))
