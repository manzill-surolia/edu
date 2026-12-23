"""S4.2: one search is not the full list, and the answer is checked in both directions."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from agent.coding_tools import CodingTools
from agent.explore import compare, explore, main
from claude_env import ScriptedClient, reply, text
from demo.explore_replies import FUNCTION, SCRIPT, TASK


class ExploreTest(unittest.TestCase):
    def setUp(self):
        self.ws = CodingTools()

    def test_one_grep_misses_the_callers_behind_the_wrapper(self):
        _, missed, _ = compare(self.ws.Grep(FUNCTION), self.ws, FUNCTION)
        self.assertEqual(missed, ["shop/invoice.py", "shop/labels.py", "shop/nightly.py"])

    def test_following_the_names_finds_them_all(self):
        answer = explore(ScriptedClient(SCRIPT), self.ws, TASK)
        self.assertEqual(compare(answer, self.ws, FUNCTION)[1:], ([], []))

    def test_naming_every_file_is_not_a_good_answer(self):
        _, missed, others = compare("\n".join(self.ws.files()), self.ws, FUNCTION)
        self.assertEqual(missed, [])
        self.assertIn("shop/tax.py", others)

    def test_the_explorer_gets_no_tool_that_changes_something(self):
        client = ScriptedClient(SCRIPT)
        explore(client, self.ws, TASK)
        self.assertEqual([t["name"] for t in client.requests[0]["tools"]], ["Grep", "Glob", "Read"])

    def test_with_live_your_own_question_replaces_the_sample(self):
        question, client = "Where is the tax rate set?", ScriptedClient([reply("end_turn", text("In shop/tax.py."))])
        with patch("agent.explore.LIVE", True), patch("claude_env.get_client", return_value=client), \
                patch("sys.argv", ["explore", "--live", question]), redirect_stdout(StringIO()) as out:
            main()
        self.assertEqual(client.requests[0]["messages"][0]["content"], question)
        self.assertNotIn("calling files named", out.getvalue())  # that check fits only the sample question


if __name__ == "__main__":
    unittest.main()
