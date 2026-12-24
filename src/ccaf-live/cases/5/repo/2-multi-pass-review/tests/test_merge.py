"""C5.2: the merge drops repeats and nothing else, and it finds the same code with two verdicts."""

import unittest

from evals.score import DIFF
from review.diff import changed_files
from review.merge import comment, disagreements, merge

FILES = changed_files(DIFF)
RECEIVING, RETURNS = ("stock/receiving.py", 10), ("stock/returns.py", 10)  # the same line of code


def local(place, category="logic_error", severity="HIGH", says="x"):
    return {"file": place[0], "line": place[1], "explanation": says, "suggested_fix": "y", "category": category, "severity": severity}


def across(start, end, category="inconsistent_pattern", severity="MEDIUM", says="x"):
    return {"from": dict(zip(("file", "line"), start)), "to": dict(zip(("file", "line"), end)), "explanation": says,
            "category": category, "severity": severity}


class MergeTest(unittest.TestCase):
    def test_the_same_code_in_two_files_is_a_repeat_only_when_both_are_reported(self):
        both = merge([local(RECEIVING), local(RETURNS)], [across(RECEIVING, RETURNS)], FILES)
        self.assertEqual((len(both["integration"]), len(both["dropped"])), (0, 1))
        one = merge([local(RECEIVING)], [across(RECEIVING, RETURNS)], FILES)
        self.assertEqual((len(one["integration"]), len(one["dropped"])), (1, 0))

    def test_a_broken_contract_is_never_a_repeat_of_local_issues(self):
        kept = merge([local(RECEIVING), local(RETURNS)], [across(RECEIVING, RETURNS, "api_contract_break")], FILES)
        self.assertEqual(kept["integration"][0]["same_files"], ["L1", "L2"])

    def test_of_two_equal_issues_the_worse_one_stays(self):
        review = merge([local(RETURNS, severity="MEDIUM"), local(RETURNS, severity="CRITICAL"), local(RETURNS, "type_error")], [], FILES)
        self.assertEqual([(issue["id"], issue["severity"]) for issue in review["local"]], [("L1", "CRITICAL"), ("L2", "HIGH")])
        self.assertEqual(len(review["dropped"]), 1)

    def test_two_different_bugs_on_one_line_both_stay(self):
        here = [local(RETURNS, says="a quantity of 0 becomes 1"), local(RETURNS, says="a text as quantity stops the function")]
        between = [across(RECEIVING, RETURNS, "data_flow_error", says=text) for text in ("units and cases", "a missing person")]
        review = merge(here, between, FILES)
        self.assertEqual((len(review["local"]), len(review["integration"]), review["dropped"]), (2, 2, []))

    def test_two_reported_lines_with_different_code_are_no_repeat(self):
        for other in (("stock/suppliers.py", 16), ("stock/receiving.py", 11), ("stock/not_here.py", 1)):
            review = merge([local(RECEIVING), local(other)], [across(RECEIVING, other)], FILES)
            self.assertEqual((len(review["integration"]), review["dropped"]), (1, []))

    def test_an_issue_of_pass_2_about_one_file_is_marked(self):
        for end in (("stock/receiving.py", 11), ("stock/not_here.py", 1)):
            review = merge([], [across(RECEIVING, end, "data_flow_error")], FILES)
            self.assertIn("check it by hand", comment(review, [], {}))


class DisagreementTest(unittest.TestCase):
    def test_the_same_line_with_two_verdicts_is_found(self):
        review = merge([local(RECEIVING)], [], FILES)
        found = disagreements(review, FILES)
        self.assertEqual([place for _, place in found], [RETURNS])
        self.assertIn("L1 is about stock/receiving.py:10, and stock/returns.py:10 has the same code", comment(review, found, {}))

    def test_no_disagreement_when_either_pass_reports_the_other_line(self):
        self.assertEqual(disagreements(merge([local(RECEIVING), local(RETURNS)], [], FILES), FILES), [])
        self.assertEqual(disagreements(merge([local(RECEIVING)], [across(RECEIVING, RETURNS)], FILES), FILES), [])

    def test_short_missing_and_deleted_lines_say_nothing(self):
        for line in (14, 0, 999):  # "return total" stands in both files; there is no line 0 or 999
            self.assertEqual(disagreements(merge([local(("stock/receiving.py", line))], [], FILES), FILES), [])
        self.assertEqual(disagreements(merge([local(("stock/not_here.py", 3))], [], FILES), FILES), [])


class CommentTest(unittest.TestCase):
    def test_the_text_of_an_issue_stays_on_its_line_and_calls_nobody(self):
        text = comment(merge([local(RETURNS, says="one\n\n# two @everyone <img>")], [], FILES), [], {})
        line = next(line for line in text.splitlines() if "L1" in line)
        self.assertIn("one # two", line)
        self.assertNotIn("@everyone", line)
        self.assertNotIn("<", line)


if __name__ == "__main__":
    unittest.main()
