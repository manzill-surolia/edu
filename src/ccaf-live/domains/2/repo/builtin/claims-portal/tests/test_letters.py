import unittest

from portal.letters import amount_lines, payout_letter, refusal_letter
from portal.records import open_claim


def figures(letter):
    return [line.split(":")[0] for line in letter.splitlines()[2:] if ": $" in line]


class LetterTest(unittest.TestCase):
    def setUp(self):
        self.claim = open_claim("TC-118")

    def test_payout_letter_shows_each_figure_once(self):  # issue #7
        self.assertEqual(figures(payout_letter(self.claim, 565)), ["Your loss", "Deductible", "We pay you"])

    def test_refusal_letter_shows_loss_and_deductible(self):
        self.assertEqual(figures(refusal_letter(self.claim, "No bill.")), ["Your loss", "Deductible"])

    def test_amount_lines_are_loss_and_deductible(self):
        self.assertEqual(amount_lines(self.claim), ["Your loss: $640.00", "Deductible: $75.00"])
