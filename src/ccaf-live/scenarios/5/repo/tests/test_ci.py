"""S5.6: the gate fails closed, and the batch holds what has no one waiting for it."""

import re
import unittest
from types import SimpleNamespace as Obj

from ci.gate import gate
from ci.nightly_batch import build_requests, collect
from ci.pipeline import JOBS, WORKFLOW, choose
from review.headless import review_command
from runner.claude_cli import ROOT, for_claude, run

# A line of the workflow's prepare step: the files it reads, and the file it writes for the claude command.
PREPARED = r"python3 -m runner\.claude_cli ([\w./ ]+) > ([\w.]+)"


class GateTest(unittest.TestCase):
    def test_high_blocks_and_medium_is_a_note(self):
        self.assertEqual(gate(run([], "gate/one_high"))[0], 1)
        self.assertEqual(gate(run([], "gate/medium_only"))[0], 0)

    def test_an_unfinished_review_never_passes(self):
        self.assertEqual(gate(run([], "gate/outage"))[0], 2)
        self.assertEqual(gate({})[0], 2)

    def test_text_from_the_review_cannot_start_a_github_command(self):
        finding = {"severity": "low", "file": "a.py", "line": 1, "issue": "x\n::error::fake"}
        _, lines = gate({"subtype": "success", "is_error": False, "structured_output": {"findings": [finding]}})
        self.assertNotIn("\n", lines[0])

    def test_the_workflow_uses_files_that_exist(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        given = [path for paths, _ in re.findall(PREPARED, text) for path in paths.split()]
        paths = given + re.findall(r"\$\(cat (schemas/[\w.]+)\)", text)
        self.assertEqual(paths, ["prompts/review_diff.md", "shop/CLAUDE.md", "REVIEW.md", "schemas/findings.json"])
        for path in paths:
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("python3 -m ci.gate review.json", text)

    def test_the_workflow_sends_the_same_text_as_your_computer_without_notes(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        # One step writes the prompt and the rules without their notes for people. The claude command must read
        # those two files: with the originals, the S5.x notes would reach Claude in CI.
        prepared = re.findall(PREPARED, text)
        self.assertEqual(prepared, [("prompts/review_diff.md", "prompt.md"),
                                    ("shop/CLAUDE.md REVIEW.md", "rules.md")])
        self.assertIn('-p "$(cat prompt.md)"', text)
        self.assertIn('--append-system-prompt "$(cat rules.md)"', text)
        for original in ("$(cat prompts/", "$(cat REVIEW.md", "$(cat shop/"):
            self.assertNotIn(original, text)
        # The same prompt and REVIEW.md as review/headless.py sends. --bare skips CLAUDE.md, so it goes first.
        (prompt, _), (rules, _) = prepared
        local = review_command()
        self.assertEqual(for_claude(prompt), local[local.index("-p") + 1])
        self.assertTrue(for_claude(*rules.split()).endswith(local[local.index("--append-system-prompt") + 1]))
        self.assertNotIn("<!--", for_claude(*rules.split()))

    def test_the_workflow_reviews_this_pull_request_only_and_has_limits(self):
        # base.sha can be older than the base branch the checkout was merged into. A diff from there also
        # holds what other people merged since.
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("git diff HEAD^1 HEAD > pr.diff", text)
        self.assertNotIn("base.sha", text)
        self.assertIn("--max-turns 15 --max-budget-usd 2", text)


class BatchTest(unittest.TestCase):
    def test_someone_waiting_or_a_tool_loop_means_no_batch(self):
        self.assertIn("now", choose(somebody_waits=True, needs_tools=False))
        self.assertIn("claude -p", choose(somebody_waits=False, needs_tools=True))

    def test_an_overnight_report_is_a_batch(self):
        # It is read the next morning, less than 24 hours later, but nobody is blocked when it comes late.
        waits, needs_tools = {job: rest for job, *rest in JOBS}["tech-debt report, read next morning"]
        self.assertIn("Batches", choose(waits, needs_tools))

    def test_one_request_per_file_with_the_standards_in_it(self):
        requests = build_requests()
        self.assertEqual({r["custom_id"] for r in requests}, {"tests-cart", "tests-discounts", "tests-payments"})
        for r in requests:
            self.assertIn("## Testing standards", r["params"]["messages"][0]["content"])

    def test_only_the_failed_requests_are_sent_again(self):
        self.assertEqual([r["custom_id"] for r in build_requests(["tests-cart"])], ["tests-cart"])
        with self.assertRaises(KeyError):  # a typing error is not left out silently
            build_requests(["tests-crat"])

    def test_results_are_matched_by_custom_id_and_failed_ones_sent_again(self):
        def answered(stop_reason: str):
            content = [Obj(type="text", text='{"tests": []}')]
            return Obj(type="succeeded", message=Obj(stop_reason=stop_reason, content=content))

        results = [Obj(custom_id="tests-payments", result=Obj(type="expired")),
                   Obj(custom_id="tests-cart", result=answered("end_turn")),
                   Obj(custom_id="tests-discounts", result=answered("max_tokens"))]
        client = Obj(messages=Obj(batches=Obj(results=lambda batch_id: iter(results))))
        done, again = collect(client, "batch")
        self.assertEqual(done, {"tests-cart": []})
        self.assertEqual(again, ["tests-payments", "tests-discounts"])


if __name__ == "__main__":
    unittest.main()
