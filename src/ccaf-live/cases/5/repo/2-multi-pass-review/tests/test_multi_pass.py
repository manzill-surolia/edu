"""C5.2: a pass can only find what its request holds, and a pass that failed is not a clean one."""

import json
import unittest

from ci.job import join, load, run_pass
from demo.stand_in import stand_in
from evals.score import BUGS, DIFF, verdict
from review.command import ROOT, build_command, why_unfinished
from review.diff import as_text, changed_files, paths_in
from review.merge import merge
from review.multi_pass import TOGETHER, Reviewer
from review.prompts import LOCAL_PROMPT

FILES = changed_files(DIFF)
INSIDE, BETWEEN = BUGS[:6], BUGS[6:]


def review(files=FILES, claude=stand_in):
    """Both passes. Returns the commands with their text, the reviewer and the merged result."""
    calls = []

    def spy(command, text):
        calls.append((command, text))
        return claude(command, text)

    reviewer = Reviewer(spy)
    local = reviewer.local_pass(files)
    return calls, reviewer, merge(local, reviewer.integration_pass(files), files)


class RequestsTest(unittest.TestCase):
    def test_one_request_per_file_then_one_with_all(self):
        calls, _, _ = review()
        self.assertEqual([paths_in(text) for _, text in calls], [[path] for path in FILES] + [list(FILES)])

    def test_every_file_gets_the_same_prompt_in_a_new_session(self):
        calls, _, _ = review()
        self.assertEqual({tuple(command) for command, _ in calls[:-1]}, {tuple(build_command(LOCAL_PROMPT, "local-review"))})
        for command, _ in calls:
            self.assertFalse({"-c", "--continue", "-r", "--resume"} & set(command))

    def test_pass_2_gets_the_code_and_not_the_list_of_pass_1(self):
        calls, _, merged = review()
        for issue in merged["local"]:
            self.assertNotIn(issue["explanation"], calls[-1][1] + calls[-1][0][3])

    def test_no_request_of_pass_1_can_show_a_bug_between_files(self):
        _, reviewer, merged = review()
        everything = merged["local"] + merged["integration"]
        pass_1 = [text for name, text in reviewer.sent.items() if name != TOGETHER]
        self.assertEqual({verdict(bug, pass_1, everything) for bug in BETWEEN}, {"can't see"})
        self.assertEqual({verdict(bug, reviewer.answered(), everything) for bug in BUGS}, {"found"})

    def test_without_the_caller_pass_2_cannot_see_it_either(self):
        files = {path: rows for path, rows in FILES.items() if path != "stock/orders.py"}
        _, reviewer, merged = review(files)
        self.assertEqual([issue["category"] for issue in merged["integration"]], ["data_flow_error"])
        self.assertEqual(verdict(BETWEEN[0], reviewer.answered(), merged["integration"]), "can't see")

    def test_the_old_pass_saw_every_line_and_missed_bugs_all_the_same(self):
        old = Reviewer(stand_in)
        issues = old.one_pass(FILES)
        self.assertEqual(paths_in(old.sent[TOGETHER]), list(FILES))
        self.assertEqual([verdict(bug, old.answered(), issues) for bug in INSIDE],
                         ["found", "found", "found", "missed", "missed", "missed"])

    def test_the_code_sets_the_file_name(self):
        def wrong_file(command, text):
            answer = stand_in(command, text)
            for issue in answer["structured_output"]["issues"]:
                if "file" in issue:
                    issue["file"] = "stock/levels.py"  # a file this request doesn't hold
            return answer
        self.assertEqual({issue["file"] for issue in Reviewer(wrong_file).local_pass(FILES)},
                         {at["file"] for bug in INSIDE for at in bug["places"]})

    def test_a_pull_request_with_one_file_needs_no_pass_2(self):
        calls, _, merged = review({"stock/returns.py": FILES["stock/returns.py"]})
        self.assertEqual((len(calls), len(merged["local"]), merged["integration"]), (1, 1, []))


class FailedPassTest(unittest.TestCase):
    def test_what_counts_as_unfinished(self):
        good = {"subtype": "success", "is_error": False, "structured_output": {"issues": []}}
        self.assertIsNone(why_unfinished(good))
        for broken in (None, [], {}, good | {"subtype": "error_max_turns"}, good | {"is_error": True, "result": "overloaded"},
                       good | {"structured_output": None}, good | {"structured_output": {"issues": None}}):
            self.assertTrue(why_unfinished(broken), broken)

    def test_a_file_nobody_read_is_named_and_not_clean(self):
        def fails_once(command, text):
            return {"subtype": "error_max_turns"} if paths_in(text) == ["stock/suppliers.py"] else stand_in(command, text)
        local, across = run_pass("local", FILES, fails_once), run_pass("integration", FILES, fails_once)
        text, code = join(FILES, local, across)
        self.assertEqual(local["failed"], {"stock/suppliers.py": "error_max_turns"})
        self.assertNotIn("stock/suppliers.py", {issue["file"] for issue in local["issues"]})
        self.assertIn("- stock/suppliers.py: error_max_turns", text)
        self.assertEqual(code, 2)

    def test_a_lost_result_is_not_an_empty_one(self):
        text, code = join(FILES, load("no-such-file.json"), run_pass("integration", FILES, stand_in))
        self.assertIn("no-such-file.json: no result", text)
        self.assertIn("nothing found in what was reviewed", text)
        self.assertEqual(code, 2)

    def test_a_complete_review_ends_with_0(self):
        text, code = join(FILES, run_pass("local", FILES, stand_in), run_pass("integration", FILES, stand_in))
        self.assertEqual(code, 0)
        self.assertNotIn("Not reviewed", text)


class SetUpTest(unittest.TestCase):
    def test_an_issue_of_pass_2_needs_two_places(self):
        shape = json.loads(build_command("", "integration-review")[-1])["properties"]["issues"]["items"]
        self.assertLessEqual({"from", "to"}, set(shape["required"]))
        for schema in ("local-review", "integration-review"):  # the last field is short, see the docs on structured outputs
            shape = json.loads(build_command("", schema)[-1])["properties"]["issues"]["items"]
            self.assertEqual(list(shape["properties"])[-1], "severity")

    def test_the_job_that_writes_the_comment_has_no_api_key(self):
        text = (ROOT / ".github" / "workflows" / "review-multi-pass.yml").read_text(encoding="utf-8").split("\njobs:\n")[1]
        reviews, last = text.split("  consolidate-results:")
        self.assertIn("needs: [local-analysis, integration-analysis]", last)
        self.assertIn("pull-requests: write", last)
        self.assertNotIn("ANTHROPIC_API_KEY", last)
        self.assertNotIn("write", reviews)
        self.assertNotIn("needs:", reviews)  # the two passes run side by side


class DiffTest(unittest.TestCase):
    def test_deleted_renamed_and_binary_files(self):
        diff = ("diff --git a/old.py b/old.py\ndeleted file mode 100644\n--- a/old.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-x = 1\n---- y\n"
                "diff --git a/a.py b/b.py\nsimilarity index 100%\nrename from a.py\nrename to b.py\n"
                "diff --git a/logo.png b/logo.png\nBinary files a/logo.png and b/logo.png differ\n"
                "diff --git a/my file.py b/my file.py\n--- a/my file.py\t\n+++ b/my file.py\t\n@@ -4 +4,2 @@ def f():\n x\n+=== trap.py\n"
                "\\ No newline at end of file\n")
        files = changed_files(diff)
        self.assertEqual(files, {"old.py": [(0, "-", "x = 1"), (0, "-", "--- y")], "my file.py": [(4, " ", "x"), (5, "+", "=== trap.py")]})
        self.assertEqual(paths_in(as_text(files)), ["old.py", "my file.py"])  # code can't pretend to be another file


if __name__ == "__main__":
    unittest.main()
