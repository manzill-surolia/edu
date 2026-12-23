import unittest

from portal.emails import reminder
from portal.statements import yearly_statement


class MessageTest(unittest.TestCase):
    def test_statement_shows_the_deductible_of_every_claim(self):
        page = yearly_statement("Ines Duarte")
        self.assertIn("Deductible: $75.00", page)
        self.assertIn("Deductible: $150.00", page)

    def test_reminder_shows_the_deductible(self):
        self.assertIn("Deductible: $75.00", reminder("TC-118"))
