"""C5.3 · The checks find a bad test by what it does, not by its name, and leave a good one alone."""

import unittest

from billing import refunds
from checks.generated import BROKEN, EDGE_CASE, OWN_DATA, REPEAT, problems
from demo.stand_in import stand_in
from refine.request import read_code, request_for
from refine.standards import standards
from tests.helpers import LOGIN, PAYMENTS, PULLS, REFUNDS, REPORTS, file_with

THIRD = 'third: self.assertEqual(refund(create_invoice("99.99"), "0.3333"), Decimal("33.33"))'


def kinds(pull, code):
    return [one.kind for one in problems(pull, code)]


class Checks(unittest.TestCase):
    def test_a_test_that_fails_without_the_change_is_good(self):
        self.assertEqual(problems(REFUNDS, file_with(THIRD)), [])

    def test_a_name_proves_nothing(self):
        # the name says rounding, the values come out even on the old code too
        code = file_with('rounding: self.assertEqual([refund(create_invoice("20.00"), s) for s in ("0.1", "0.2")], [2, 4])')
        self.assertEqual(kinds(REFUNDS, code), [EDGE_CASE])

    def test_data_built_by_hand_is_found_under_any_name(self):
        for imports in ("from billing.records import Invoice", "from billing.records import Invoice as Bill",
                        "import billing.records as r; Bill = r.Invoice", "from unittest.mock import Mock as Bill"):
            self.assertEqual(kinds(REFUNDS, file_with(THIRD, imports=imports)), [OWN_DATA], imports)
        own_class = "import unittest\nfrom billing.login import login\nclass Person:\n    email, wrong_tries = '', 5\n"
        own_class += "class T(unittest.TestCase):\n    def test_a(self):\n        self.assertRaises(PermissionError, login, Person(), '')"
        self.assertEqual(kinds(LOGIN, own_class), [OWN_DATA])

    def test_other_values_of_an_existing_test_are_a_repeat(self):
        found = problems(REFUNDS, file_with(THIRD, 'quarter: self.assertEqual(refund(create_invoice("8.00"), "0.25"), Decimal("2.00"))'))
        self.assertEqual([one.text for one in found], ["test_quarter repeats test_half_of_an_invoice_goes_back"])

    def test_a_limit_or_an_empty_answer_is_no_repeat(self):
        self.assertEqual(kinds(REFUNDS, file_with(THIRD, 'nothing: self.assertEqual(refund(create_invoice(), "0"), 0)')), [])
        self.assertEqual(kinds(REPORTS, file_with('none: self.assertEqual(orders_of_day([create_order()], "2025-01-20"), [])')), [EDGE_CASE])

    def test_a_test_that_checks_nothing_is_broken(self):
        self.assertIn(BROKEN, kinds(PAYMENTS, file_with("pay: pay(create_invoice(), '1')")))
        self.assertIn(BROKEN, kinds(REFUNDS, file_with(THIRD, "other: self.assertTrue(login(create_user(), 'right-password'))")))
        self.assertIn(BROKEN, kinds(REFUNDS, file_with(THIRD, "skipped: self.skipTest('later')")))

    def test_a_test_may_compare_in_a_helper(self):
        code = file_with('third: self.same(refund(create_invoice("99.99"), "0.3333"), Decimal("33.33"))')
        code += "\n    def same(self, one, other):\n        self.assertEqual(one, other)\n"
        self.assertEqual(problems(REFUNDS, code), [])

    def test_what_fails_or_does_not_start_is_broken(self):
        for code in ("def test(:", "raise SystemExit", "import unittest\nfrom billing.refunds import refnd",
                     file_with('wrong: self.assertEqual(refund(create_invoice(), "0.5"), 49)')):
            self.assertIn(BROKEN, kinds(REFUNDS, code), code)
        self.assertEqual(kinds(REFUNDS, file_with()), [EDGE_CASE])  # no test at all: nothing is broken, the case is missing

    def test_a_file_that_reaches_for_more_than_billing_does_not_run(self):
        for line in ("import os", "from subprocess import run", "from . import x", "from unittest import case; case.sys.exit()",
                     "open('.env').read()", "().__class__", "__import__('os')", "from unittest.case import sys as s"):
            found = problems(REFUNDS, file_with(THIRD, imports=line))
            self.assertTrue(found and found[0].text.startswith("not run: "), line)

    def test_billing_is_as_before_after_a_run(self):
        before = refunds.refund
        problems(REFUNDS, file_with(THIRD))
        problems(REFUNDS, "raise ValueError")
        self.assertIs(refunds.refund, before)

    def test_all_200_can_pass(self):
        # with the whole standards the stand-in writes a good test for every client's own limit, office and word
        for pull in PULLS:
            code, _ = read_code(stand_in(**request_for(pull, standards())))
            self.assertEqual(problems(pull, code), [], pull.title)

    def test_the_limit_needs_both_sides_in_one_test(self):
        only_below = file_with("below: user = create_user(); login(user, 'x'); self.assertIsNotNone(login(user, 'right-password'))")
        self.assertEqual(kinds(LOGIN, only_below), [EDGE_CASE])


if __name__ == "__main__":
    unittest.main()
