"""S4.1: Edit protects you from a text that matches twice, and Bash proves the fix."""

import unittest

from agent.coding_tools import TEST_COMMAND, CodingTools
from agent.fix_bug import fix_bug, lines_changed
from agent.workspace import ToolError
from claude_env import ScriptedClient
from demo.fix_bug_replies import SCRIPT, TASK

PRICING = "shop/pricing.py"


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self.ws = CodingTools()

    def test_two_matches_are_refused_and_nothing_changes(self):
        before = self.ws.text(PRICING)
        with self.assertRaisesRegex(ToolError, "2 matches"):
            self.ws.Edit(PRICING, "fee += 9", "fee += 4")
        self.assertEqual(self.ws.text(PRICING), before)

    def test_grep_looks_inside_files_and_glob_only_at_names(self):
        self.assertEqual(self.ws.Grep("return_fee").splitlines(), [PRICING, "tests.py"])
        self.assertEqual(self.ws.Glob("**/*return_fee*"), "No files found")

    def test_the_agent_changes_one_line_and_the_tests_pass(self):
        with self.assertRaisesRegex(ToolError, "heavy return"):
            self.ws.Bash(TEST_COMMAND)
        fix_bug(ScriptedClient(SCRIPT), self.ws, TASK)
        self.assertEqual(len(lines_changed(self.ws)), 2)  # one line out, one line in
        self.assertIn("4 of 4 passed", self.ws.Bash(TEST_COMMAND))

    def test_replace_all_would_break_the_shipping_price(self):
        self.ws.Edit(PRICING, "fee += 9", "fee += 4", replace_all=True)
        with self.assertRaisesRegex(ToolError, "wrong  heavy parcel"):
            self.ws.Bash(TEST_COMMAND)

    def test_read_and_write_is_the_fallback_when_edit_finds_no_unique_text(self):
        lines = [line.split("\t", 1)[1] for line in self.ws.Read(PRICING).splitlines()]  # without the line numbers
        lines[-2] = lines[-2].replace("fee += 9", "fee += 4")  # the second match, in return_fee
        self.ws.Write(PRICING, "\n".join(lines) + "\n")
        self.assertEqual(len(lines_changed(self.ws)), 2)
        self.assertIn("4 of 4 passed", self.ws.Bash(TEST_COMMAND))

    def test_nothing_outside_the_copy_can_be_reached(self):
        for name in ("../secret.txt", "/etc/hosts"):
            with self.assertRaisesRegex(ToolError, "outside the project"):
                self.ws.Read(name)


if __name__ == "__main__":
    unittest.main()
