"""C6.2: what the schema lets through, the check finds, and it knows a misread figure from one that isn't there."""

import unittest

from demo.scripted_reports import FIRST, record
from reports.reader import read_labels, read_reports
from schemas.financial_tool import FIGURES, TOOL, schema_errors
from validation.figures import amounts, check

REPORTS, LABELS = read_reports(), read_labels()


def report(revenue: str, expenses: str, net_income: str, head: str = "in US dollars") -> str:
    return f"Test Co.\nSummary 2025, {head}\nTotal revenue {revenue}\nTotal expenses {expenses}\nNet income {net_income}"


class CheckTest(unittest.TestCase):
    def verdict(self, text: str, *figures) -> tuple[int, int]:
        """(how many errors can be read again, how many figures are not in the report)"""
        found = check(record(*figures), text)
        return len(found.fixable), len(found.absent)

    def test_a_wrong_net_income_fits_the_schema_and_fails_the_sum(self):
        first = FIRST["FR-101"].content[0].input  # the case study's record: 5,000,000, 3,000,000 and 1,500,000
        self.assertEqual(schema_errors(first), [])
        self.assertEqual(check(first, REPORTS["FR-101"]).fixable, ["totalRevenue - totalExpenses = 2,000,000, but netIncome is 1,500,000"])

    def test_the_figures_a_person_read_pass_where_the_report_adds_up(self):
        for report_id in ("FR-101", "FR-102"):
            self.assertEqual(self.verdict(REPORTS[report_id], *LABELS[report_id].values()), (0, 0), report_id)

    def test_a_net_income_worked_out_in_code_is_caught(self):
        # FR-102 with the misread revenue. 7,900,000 - 6,102,000 = 1,798,000, so the sum holds, but nobody printed it.
        self.assertEqual(check(record(7_900_000, 6_102_000, 1_798_000), REPORTS["FR-102"]).fixable,
                         ["netIncome: 1,798,000 is not printed on the report's line for it"])

    def test_a_figure_changed_to_make_the_sum_work_is_caught(self):
        for changed in ((6_100_000, 4_700_000, 1_400_000), (6_200_000, 4_800_000, 1_400_000), (6_200_000, 4_700_000, 1_500_000)):
            self.assertEqual(self.verdict(REPORTS["FR-104"], *changed), (1, 0), changed)

    def test_a_missing_figure_is_absent_and_so_is_a_made_up_one(self):
        self.assertEqual(self.verdict(REPORTS["FR-103"], 3_640_000, None, None), (0, 2))
        self.assertEqual(self.verdict(REPORTS["FR-103"], 3_640_000, 2_640_000, 1_000_000), (0, 2))  # the sum holds

    def test_null_for_a_printed_figure_can_be_read_again(self):
        self.assertEqual(self.verdict(REPORTS["FR-101"], 5_000_000, 3_000_000, None), (1, 0))

    def test_a_loss_is_no_error_and_a_lost_minus_sign_is(self):
        text = report("$1,000,000", "$1,250,000", "$(250,000)")
        self.assertEqual(self.verdict(text, 1_000_000, 1_250_000, -250_000), (0, 0))
        self.assertEqual(self.verdict(text, 1_000_000, 1_250_000, 250_000), (1, 0))

    def test_two_figures_in_each_others_place_are_caught(self):
        self.assertEqual(self.verdict(REPORTS["FR-101"], 3_000_000, 5_000_000, -2_000_000), (2, 0))  # this sum holds too

    def test_rounding_is_one_in_the_last_printed_digit(self):
        thousands = report("8,417", "6,102", "2,316", head="in thousands of US dollars")
        self.assertEqual(self.verdict(thousands, 8_417_000, 6_102_000, 2_316_000), (0, 0))
        words = report("$84.2 million", "$61.0 million", "$23.1 million")
        self.assertEqual(self.verdict(words, 84_200_000, 61_000_000, 23_100_000), (0, 0))
        prior_year = report("$84.2", "$61.0", "$23.2   $22.4", head="in millions of US dollars")
        self.assertEqual(self.verdict(prior_year, 84_200_000, 61_000_000, 22_400_000), (1, 0))  # 0.8 million off
        self.assertEqual(self.verdict(report("$5,000,000", "$3,000,000", "$1,990,000"), 5_000_000, 3_000_000, 1_990_000), (1, 0))

    def test_the_unit_of_the_report_counts(self):
        self.assertEqual(self.verdict(REPORTS["FR-102"], 8_417, 6_102, 2_315), (3, 0))  # the sum holds, 1,000 times too small
        self.assertEqual(amounts("Net income $4.1 million", 1), {4_100_000: 100_000})
        self.assertEqual(self.verdict(report("$8,417", "$6,102", "$2,315", head="$000"), 8_417, 6_102, 2_315), (3, 0))

    def test_dates_and_years_are_no_amounts(self):
        self.assertEqual(amounts("Net income: follows on 14 November 2025, see note 3", 1), {})

    def test_a_word_the_code_does_not_know_is_no_reason_to_drop_a_printed_figure(self):
        text = report("$900,000", "$700,000", "").replace("Net income", "Result for the year $200,000")
        self.assertEqual(self.verdict(text, 900_000, 700_000, 200_000), (0, 0))
        self.assertEqual(self.verdict(text, 900_000, 700_000, 210_000), (1, 1))  # printed nowhere, and the sum fails

    def test_a_broken_record_is_an_error_not_a_crash(self):
        good = record(5_000_000, 3_000_000, 2_000_000)
        changes = ({"netIncome": "2,000,000"}, {"netIncome": True}, {"flags": None}, {"extractionConfidence": "sure"})
        for broken in ({}, None, [], *(good | change for change in changes)):
            found = check(broken, REPORTS["FR-101"])
            self.assertTrue(found.fixable and not found.absent, broken)

    def test_the_check_cannot_tell_which_period_it_is(self):
        # A known limit: all three figures of the year before are printed and add up. Only a person's labels show it.
        self.assertEqual(self.verdict(REPORTS["FR-101"], 4_200_000, 2_700_000, 1_500_000), (0, 0))

    def test_every_field_is_required_so_a_gap_is_a_visible_null(self):
        schema = TOOL["input_schema"]
        self.assertEqual(schema["required"], list(schema["properties"]))
        self.assertEqual(schema_errors(record(None, None, None)), [])
        self.assertTrue(TOOL["strict"] and set(FIGURES) < set(schema["properties"]))


if __name__ == "__main__":
    unittest.main()
