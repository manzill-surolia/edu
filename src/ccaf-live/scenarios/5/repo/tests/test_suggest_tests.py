"""S5.5: a suggested test must be new, check something, and is worth running."""

import importlib
import sys
import unittest
from unittest import mock

from review.sources import FIRST_PUSH, SECOND_PUSH
from review.suggest_tests import existing_names, suggest_tests, why_reject
from tests.helpers import sent_by

CART = [{"price_cents": 1000, "qty": 2}, {"price_cents": 3000, "qty": 1}]  # the shop's cart_items fixture


def passes(test: dict, push) -> bool:
    """Run one suggested test against the shop's code after that push, without pytest."""
    others = {name: m for name, m in sys.modules.items() if name.split(".")[0] != "shop"}
    with mock.patch.dict(sys.modules, others, clear=True), mock.patch.object(sys, "path", [str(push), *sys.path]):
        scope = {"total": importlib.import_module("shop.cart").total}
        exec(test["code"], scope)
        try:
            scope[test["name"]](CART)
        except (AssertionError, KeyError):
            return False
    return True


class SuggestTestsTest(unittest.TestCase):
    def setUp(self):
        self.tests = suggest_tests("shop/cart.py")
        self.kept = [t for t in self.tests if not why_reject(t, existing_names())]

    def test_the_existing_tests_and_fixtures_are_sent(self):
        [(_, stdin, cwd)] = sent_by(lambda: suggest_tests("shop/cart.py"))
        self.assertIn("def test_total_without_code", stdin)
        self.assertIn("def cart_items", stdin)
        self.assertEqual(cwd, FIRST_PUSH)  # in the shop, so its testing standards in shop/CLAUDE.md load

    def test_a_copy_and_an_empty_test_are_rejected(self):
        reasons = {t["name"]: why_reject(t, existing_names()) for t in self.tests}
        self.assertIn("exists", reasons["test_total_without_code"])
        self.assertIn("checks nothing", reasons["test_total_accepts_vip_code"])
        self.assertIn("not valid", why_reject({"code": "def test_x(:"}, set()))

    def test_the_kept_tests_fail_on_the_bugs_and_pass_after_the_fix(self):
        self.assertEqual(len(self.kept), 2)
        for test in self.kept:
            self.assertFalse(passes(test, FIRST_PUSH), test["name"])
            self.assertTrue(passes(test, SECOND_PUSH), test["name"])


if __name__ == "__main__":
    unittest.main()
