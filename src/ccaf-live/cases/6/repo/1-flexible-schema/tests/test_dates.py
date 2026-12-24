"""C6.1: a date is kept only when the printed text has one reading and Claude gave the same date."""

import unittest

from documents.reader import read_claims
from prompts.load import date_rules, load
from validation.dates import MONTH_FIRST, printed, readings, settle


def claude(raw, day, sure="certain") -> dict:
    return {"claimDateRaw": raw, "claimDateNormalized": day, "dateConfidence": sure}


class DatesTest(unittest.TestCase):
    def test_every_format_has_the_readings_it_can_have(self):
        for raw, days in {"2024-01-15": ["2024-01-15"], "01/15/2024": ["2024-01-15"], "15/01/2024": ["2024-01-15"],
                          "Jan 15, 2024": ["2024-01-15"], "15 January 2024": ["2024-01-15"], "Sept. 3, 2024": ["2024-09-03"],
                          "03/04/2024": ["2024-03-04", "2024-04-03"], "05/05/2024": ["2024-05-05"],  # both orders: one day
                          "02/30/2024": [], "01/15/24": [], "Marble 3, 2024": [], "last Friday": [], "": []}.items():
            self.assertEqual(readings(raw), days, raw)

    def test_the_prompts_rules_and_the_code_agree(self):
        rules = date_rules(load("flexible"))
        self.assertEqual(len(rules), 8)
        for shown, day, sure, why in rules:
            self.assertTrue(why, shown)  # every rule gives its reason
            if shown[0] in "0123456789(N":  # the other two rows describe a form, not a date
                record = claude(shown.removeprefix(f"({MONTH_FIRST}) "), None if day == "null" else day, sure)
                kept, _ = settle(record, f"claim_date  {shown}")
                self.assertEqual(kept or "null", day, shown)

    def test_a_guess_is_never_kept_however_sure_claude_is(self):
        for day in ("2024-03-04", "2024-04-03"):
            for sure in ("certain", "probable", "unclear"):
                kept, why = settle(claude("03/04/2024", day, sure), "claim_date  03/04/2024")
                self.assertIsNone(kept)
                self.assertIn("2024-03-04 or 2024-04-03", why)

    def test_only_an_order_printed_beside_this_date_decides(self):
        same = claude("03/04/2024", "2024-03-04")
        for form, day in {"claim_date (MM/DD/YYYY) 03/04/2024": "2024-03-04", "claim_date 03/04/2024 (mm/dd/yyyy)": "2024-03-04",
                          "claim_date (DD/MM/YYYY) 03/04/2024": None,  # April 3, so Claude's March 4 is wrong
                          "born (MM/DD/YYYY) 07/08/1980\nclaim_date 03/04/2024": None,  # the order is for another date
                          "born (MM/DD/YYYY) 07/08/1980  claim_date 03/04/2024": None,
                          "claim_date 03/04/2024\nreceived (MM/DD/YYYY) 03/04/2024": None}.items():
            self.assertEqual(settle(same, form)[0], day, form)

    def test_a_date_that_is_not_printed_or_not_the_same_is_not_kept(self):
        form = "claim_date  15/01/2024"
        self.assertEqual(settle(claude("15/01/2024", "2024-01-15", "probable"), form), ("2024-01-15", ""))
        for record in (claude("15/01/2024", "2024-01-16"), claude("15/01/2024", None, "unclear"), claude("15/01/2024", "2024-01-15", None),
                       claude("2024-01-15", "2024-01-15"), claude("5/01/2024", "2024-01-05"),  # a part of the printed date
                       claude("", "2024-01-15"), claude(None, "2024-01-15")):
            self.assertIsNone(settle(record, form)[0], record)
        self.assertFalse(printed("CLM-100", "claim_id CLM-1001"))

    def test_no_example_date_is_in_a_form(self):
        forms = "\n".join(read_claims().values())
        for shown, *_ in date_rules(load("flexible")):
            self.assertNotIn(shown.removeprefix(f"({MONTH_FIRST}) "), forms)


if __name__ == "__main__":
    unittest.main()
