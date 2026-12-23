import unittest

from portal.claim_form import new_claim

GIVEN = {"customer": "Marek Novak", "what": "train missed", "day": "3.12.2026", "amount": 80}


class ClaimFormTest(unittest.TestCase):
    def test_a_date_gets_one_form(self):
        self.assertEqual(new_claim(GIVEN)["day"], "2026-12-03")

    def test_an_empty_field_is_named(self):
        with self.assertRaisesRegex(ValueError, "what"):
            new_claim({**GIVEN, "what": ""})
