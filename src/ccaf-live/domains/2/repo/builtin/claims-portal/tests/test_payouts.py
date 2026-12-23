import unittest

from portal import outbox, transfers
from portal.payouts import pay_claim, refuse_claim


class PayoutTest(unittest.TestCase):
    def setUp(self):
        transfers.ORDERED.clear()
        outbox.WAITING.clear()

    def test_a_payout_orders_the_money_and_posts_a_letter(self):
        self.assertEqual(pay_claim("TC-118")["amount"], 565)
        self.assertIn("We pay you: $565.00", outbox.WAITING[0]["text"])

    def test_no_claim_is_paid_twice(self):
        pay_claim("TC-127")
        self.assertRaises(ValueError, pay_claim, "TC-127")
        self.assertEqual(len(transfers.ORDERED), 1)

    def test_a_refusal_moves_no_money(self):
        refuse_claim("TC-125", "The trip was not insured.")
        self.assertEqual((len(outbox.WAITING), transfers.ORDERED), (1, []))
