"""S4.5: the notes on disk are enough to go on, and a changed file is named."""

import unittest

from agent.coding_tools import CodingTools
from agent.legacy_session import code_map, fork, pick_up
from agent.scratchpad import Scratchpad
from claude_env import ScriptedClient, reply, text
from demo.session_replies import COLLEAGUE_EDIT

HISTORY = [{"role": "user", "content": "Plan the tests."}, {"role": "assistant", "content": "Done."}]


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.ws = CodingTools()
        self.pad = Scratchpad(self.ws)
        self.pad.write_plan(["shop/pricing.py: every price starts here"])
        self.pad.note("shop/nightly.py changes\ntax.RATE")
        for name in ("shop/pricing.py", "shop/invoice.py", "shop/tax.py"):
            self.pad.read(name)

    def test_a_new_session_gets_everything_from_the_file(self):
        later = Scratchpad(self.ws).load()
        self.assertEqual((later.version, later.plan, later.findings, later.seen),
                         (1, self.pad.plan, ["shop/nightly.py changes tax.RATE"], self.pad.seen))

    def test_one_changed_file_is_named_and_the_session_goes_on(self):
        self.ws.Edit(**COLLEAGUE_EDIT)
        messages, options = pick_up(HISTORY, self.pad)
        self.assertEqual(messages[:2], HISTORY)
        self.assertIn("changed since you read them: shop/pricing.py.", messages[-1]["content"])
        self.assertIn("resume", options)

    def test_mostly_changed_files_start_a_new_session_from_the_notes(self):
        for name in ("shop/pricing.py", "shop/invoice.py"):
            self.ws.Write(name, "# rewritten")
        messages, options = pick_up(HISTORY, self.pad)
        self.assertEqual((len(messages), options), (1, {}))
        self.assertIn("# Findings\n- shop/nightly.py changes tax.RATE", messages[0]["content"])

    def test_a_file_has_one_name_however_claude_writes_it(self):
        for name in ("./shop/pricing.py", str(self.ws.root / "shop" / "pricing.py")):
            self.pad.read(name)
        self.assertEqual(len(self.pad.seen), 3)
        self.assertEqual(self.pad.changed(), [])

    def test_without_notes_the_next_session_asks_the_first_question_again(self):
        lines = []
        messages, options = pick_up(HISTORY, Scratchpad(CodingTools()).load(), lines.append)
        self.assertEqual((messages, options), (HISTORY[:1], {}))
        self.assertIn("no notes", lines[0])

    def test_a_fork_leaves_the_original_history_alone(self):
        history = list(HISTORY)
        fork(ScriptedClient([reply("end_turn", text("A risk."))]), history, self.pad, "fix it first")
        self.assertEqual(history, HISTORY)

    def test_the_map_puts_the_most_used_module_first(self):
        self.assertTrue(code_map(self.ws).startswith("shop.pricing  5 depend on it, has tests"))


if __name__ == "__main__":
    unittest.main()
