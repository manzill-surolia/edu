"""S5.1: the review can be read by a script, and a failed run is never read as a clean one."""

import json
import unittest
from unittest.mock import Mock, patch

from review.headless import review_command, review_diff, why_unfinished
from runner.claude_cli import ROOT, load_prompt, run


class HeadlessTest(unittest.TestCase):
    def setUp(self):
        self.cmd = review_command()

    def value(self, flag: str) -> str:
        return self.cmd[self.cmd.index(flag) + 1]

    def test_it_runs_without_a_person(self):
        self.assertEqual(self.cmd[:2], ["claude", "-p"])
        self.assertEqual(self.value("--permission-mode"), "dontAsk")
        self.assertEqual(self.value("--tools"), "Read,Grep,Glob")  # nothing that writes or runs commands

    def test_the_schema_goes_in_as_text(self):
        self.assertEqual(self.value("--output-format"), "json")
        self.assertIn("findings", json.loads(self.value("--json-schema"))["properties"])

    def test_claude_code_itself_stops_a_run_without_end(self):
        self.assertEqual((self.value("--max-turns"), self.value("--max-budget-usd")), ("15", "2"))

    def test_the_review_rules_are_added_to_the_system_prompt(self):
        self.assertEqual(self.value("--append-system-prompt-file"), str(ROOT / "REVIEW.md"))
        self.assertNotIn("--system-prompt", self.cmd)  # that one would replace Claude Code's own

    def test_four_failed_runs_are_all_caught(self):
        for name in ("max_turns", "max_budget", "api_error", "no_data"):
            self.assertTrue(why_unfinished(run([], f"headless/{name}")), name)
        self.assertTrue(why_unfinished({}))  # claude never started

    def test_a_finished_run_is_usable(self):
        self.assertIsNone(why_unfinished(review_diff()))

    def test_the_workflow_can_send_the_same_prompt_file(self):
        # The workflow uses `cat`, which doesn't remove notes for people. So this file has none.
        raw = (ROOT / "prompts" / "review_diff.md").read_text(encoding="utf-8")
        self.assertEqual(load_prompt("review_diff"), raw.strip())

    def test_npms_claude_cmd_is_refused_before_it_cuts_the_prompt(self):
        subprocess = Mock()  # nothing is started
        with patch("runner.claude_cli.LIVE", True), patch("shutil.which", return_value="C:\\npm\\claude.CMD"), \
                patch.dict("sys.modules", subprocess=subprocess), self.assertRaises(SystemExit) as stop:
            run(self.cmd, "headless/review")
        self.assertIn("native Windows install", str(stop.exception))
        subprocess.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
