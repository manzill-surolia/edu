"""C2.5: each issue lands on its own line, no issue gets lost, and a second push doesn't repeat a comment."""

import json
import unittest

from ci.github_api import GitHub, Refused
from ci.post_comments import comment_text, issues_of, post
from ci.read_result import read_result
from demo import pull_request_87 as demo
from tests.helpers import AUTH, BOOKINGS, SHOWN, github, issue, review

SCRIPTED = read_result(demo.scripted("review.json"))[0]


class PostCommentsTest(unittest.TestCase):
    def setUp(self):
        self.github = github()

    def test_three_inline_comments_and_one_summary(self):
        post(SCRIPTED, SHOWN, self.github)
        self.assertEqual([(c["path"], c["line"], c["commit_id"]) for c in self.github.on_lines],
                         [(AUTH, 10, demo.COMMIT), (BOOKINGS, 24, demo.COMMIT), (BOOKINGS, 13, demo.COMMIT)])
        self.assertEqual(len(self.github.on_pull_request), 1)
        self.assertEqual(len(self.github.calls), 4)  # the line outside the diff was not even tried

    def test_the_line_of_each_scripted_issue_holds_the_fault(self):
        root = demo.HERE.parent
        code = {file["path"]: (root / file["path"]).read_text(encoding="utf-8").splitlines() for file in SCRIPTED["files"]}
        faults = [code[i["path"]][i["line"] - 1] for i in issues_of(SCRIPTED)]
        for fault, line in zip(('" + email + "', "rows[0].starts_at", "rejectUnauthorized: false", "FROM bikes"), faults):
            self.assertIn(fault, line)

    def test_an_issue_outside_the_diff_is_in_the_summary(self):
        done = post(SCRIPTED, SHOWN, self.github)
        self.assertEqual([i["path"] for i in done.in_summary], ["src/lib/db.js"])
        self.assertIn("src/lib/db.js:6 [HIGH] security", self.github.on_pull_request[0]["body"])

    def test_without_the_check_the_loop_stops_before_the_last_issue(self):
        # The case study's loop: post every issue, expect no answer but "created".
        with self.assertRaises(Refused):
            for found in issues_of(SCRIPTED):
                self.github.call("POST", "/repos/o/r/pulls/87/comments",
                                 {"path": found["path"], "line": found["line"], "body": comment_text(found)})
        self.assertEqual(len(self.github.on_lines), 2)  # the third is refused, so the fourth is never tried

    def test_a_line_that_github_refuses_all_the_same_is_in_the_summary(self):
        everything = SHOWN | {(AUTH, 999)}  # our list says yes, GitHub says no
        done = post(review(issue(line=999), issue(line=10)), everything, self.github)
        self.assertEqual([i["line"] for i in done.on_line], [10])
        self.assertIn(f"{AUTH}:999", done.summary)

    def test_another_error_is_not_swallowed(self):
        class NoPermission(type(self.github)):
            def call(self, method, path, body=None):
                if method == "POST" and "/pulls/" in path:
                    raise Refused(403)
                return []
        with self.assertRaises(Refused):
            post(SCRIPTED, SHOWN, NoPermission(demo.REPO, 87, demo.COMMIT, SHOWN))

    def test_the_next_push_repeats_nothing(self):
        post(SCRIPTED, SHOWN, self.github)
        reworded = json.loads(json.dumps(SCRIPTED).replace("The email goes into the SQL text", "SQL is built from the email"))
        done = post(reworded, SHOWN, self.github)
        self.assertEqual((len(done.on_line), len(done.already), len(self.github.on_lines)), (0, 3, 3))
        self.assertIn("SQL is built from the email", done.summary)  # and an issue without a new comment is still told

    def test_another_problem_on_the_same_line_is_new(self):
        post(review(issue(category="bug")), SHOWN, self.github)
        done = post(review(issue(category="bug"), issue(category="performance")), SHOWN, self.github)
        self.assertEqual([i["category"] for i in done.on_line], ["performance"])

    def test_a_comment_of_a_person_hides_nothing(self):
        self.github.on_lines.append({"path": AUTH, "line": 10, "body": "Is this a bug: or not?"})
        self.github.on_lines.append({"path": AUTH, "line": None, "body": None})
        self.assertEqual(len(post(review(issue()), SHOWN, self.github).on_line), 1)

    def test_approved_with_a_serious_issue_is_not_approved(self):
        self.assertIn("Overall: CHANGES_REQUESTED", post(review(issue(severity="CRITICAL"), status="APPROVED"), SHOWN, self.github).summary)
        self.assertIn("Overall: APPROVED", post(review(issue(severity="LOW"), status="APPROVED"), SHOWN, github()).summary)

    def test_a_review_without_issues_posts_a_summary_only(self):
        done = post(review(status="APPROVED"), SHOWN, self.github)
        self.assertIn("Issues: none", done.summary)
        self.assertEqual((len(self.github.on_lines), len(self.github.on_pull_request)), (0, 1))

    def test_the_summary_says_what_is_good_too(self):
        found = review(status="APPROVED")
        found["files"][0]["positive_observations"] = ["Passwords are compared with bcrypt."]
        self.assertIn(f"Done well:\n- {AUTH}: Passwords are compared with bcrypt.", post(found, SHOWN, self.github).summary)

    def test_the_request_that_goes_to_the_real_github(self):
        sent = GitHub(demo.REPO, 87, demo.COMMIT, "a-token").request("POST", "/repos/wheelhouse/bookings/pulls/87/comments", {"line": 10})
        self.assertEqual((sent.method, sent.full_url), ("POST", "https://api.github.com/repos/wheelhouse/bookings/pulls/87/comments"))
        self.assertEqual((sent.get_header("Authorization"), json.loads(sent.data)), ("Bearer a-token", {"line": 10}))


if __name__ == "__main__":
    unittest.main()
