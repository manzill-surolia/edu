"""C2.5: a run is a review only when it finished and its result is what the schema says."""

import json
import unittest

from ci.read_result import read_result, schema_errors
from demo import pull_request_87 as demo
from tests.helpers import issue, result, review


class ReadResultTest(unittest.TestCase):
    def refused(self, stdout: str, reason: str):
        found, why = read_result(stdout)
        self.assertIsNone(found)
        self.assertIn(reason, why)

    def test_a_finished_run_gives_the_review(self):
        found, why = read_result(demo.scripted("review.json"))
        self.assertEqual(why, "")
        self.assertEqual([len(file["issues"]) for file in found["files"]], [1, 2, 1])

    def test_a_review_without_issues_is_a_review(self):
        found, why = read_result(demo.scripted("no_issues.json"))
        self.assertEqual((found["files"], why), ([], ""))

    def test_a_run_that_was_stopped_is_not_a_review(self):
        self.refused(demo.scripted("max_turns.json"), "error_max_turns")
        self.refused(demo.scripted("no_match.json"), "error_max_structured_output_retries")

    def test_an_error_is_not_a_review_although_subtype_says_success(self):
        self.refused(demo.scripted("sign_in.json"), "is_error")
        self.refused(result(is_error=True, structured_output=review()), "is_error")  # not even with data in it

    def test_json_in_the_text_is_not_read(self):
        self.refused(demo.scripted("prompt_only.json"), "no structured_output")
        self.refused(result(result=json.dumps(review()), structured_output=None), "no structured_output")

    def test_no_output_and_other_output_are_not_reviews(self):
        for stdout in ("", "   ", "command not found: claude", '{"type": "result", "subtype"', "null", "[]", "{}"):
            with self.subTest(stdout=stdout):
                self.assertIsNone(read_result(stdout)[0])

    def test_data_that_breaks_the_schema_is_not_a_review(self):
        for data in ({}, [], "fine", review(issue(line="10")), review(issue(line=None)), review(issue(line=True)),
                     review(issue(severity="Blocker")), review(status="approved")):
            with self.subTest(data=data):
                self.refused(result(structured_output=data), "not what the schema says")

    def test_a_file_says_so_when_it_has_no_issues(self):
        # In the case study's schema `issues` may be missing, and its script then stops at that file.
        self.assertEqual(schema_errors(review()), [])
        self.assertEqual(schema_errors({**review(), "files": [{"path": "a.js"}]}), ["files/0: 'issues' is a required property"])


if __name__ == "__main__":
    unittest.main()
