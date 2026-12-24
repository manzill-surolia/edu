"""C5.2: the labelled bugs are real, and the diff is the code in stock/. So a finding is right or wrong, not a matter of taste."""

import unittest

from evals.score import BUGS, DIFF
from review.command import ROOT
from review.diff import changed_files, code_at
from stock import adjustments, alerts, audit, levels, orders, receiving, reservations, returns, suppliers

FILES = changed_files(DIFF)


class StockTest(unittest.TestCase):
    def setUp(self):
        for data in (levels.ON_HAND, reservations.RESERVED, audit.LOG, suppliers.SECRETS):
            data.clear()

    def test_the_bugs_inside_one_file(self):
        levels.ON_HAND.update(LAMP=10)
        self.assertEqual(adjustments.correct("LAMP", 8, "Ana"), 12)  # 8 were counted
        levels.ON_HAND.update(KETTLE=10, LAMP=5, MUG=99)
        self.assertEqual(alerts.running_out(), [])  # KETTLE is exactly at its minimum
        self.assertEqual(returns.take_back([{"sku": "MUG", "quantity": 0}], "Ana"), 1)
        self.assertFalse(reservations.reserve("W-1", "LAMP", 5))  # 5 are free
        suppliers.SECRETS["ACME"] = b"test"
        self.assertEqual(len(suppliers.delivery("ACME", {"lines": [{"sku": "MUG", "cases": 1}]}, None)), 1)  # not signed
        self.assertEqual(receiving.receive("ACME", {"lines": [{"sku": "MUG", "cases": 0}]}, None, "Ana"), 1)

    def test_the_bugs_between_two_files(self):
        self.assertEqual(orders.place("W-1", {"MUG": 3}), "confirmed")  # with nothing on the shelf
        self.assertEqual(reservations.RESERVED, {})
        message = {"lines": [{"sku": "MUG", "cases": 1}]}
        suppliers.SECRETS["ACME"] = b"test"
        self.assertEqual(receiving.receive("ACME", message, suppliers.sign("ACME", message), "Ana"), 1)  # one case, one unit

    def test_the_diff_is_the_code_in_stock(self):
        self.assertEqual(sorted(FILES), sorted(f"stock/{p.name}" for p in (ROOT / "stock").glob("*.py") if p.name != "__init__.py"))
        for path, rows in FILES.items():
            code = [(number, text) for number, _, text in rows if number]
            self.assertEqual(code, list(enumerate((ROOT / path).read_text(encoding="utf-8").splitlines(), 1)), path)

    def test_every_label_points_at_code(self):
        for bug in BUGS:
            for at in bug["places"]:
                for line in at["lines"]:
                    self.assertTrue(code_at(FILES[at["file"]], line), f"{at['file']}:{line}")


if __name__ == "__main__":
    unittest.main()
