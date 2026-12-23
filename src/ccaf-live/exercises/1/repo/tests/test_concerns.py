"""E1.5: the message is split, every concern is handled, and a gap in the reply is found by code."""

import json
import unittest

from agent.concerns import handle, missing, split
from backend import expenses
from claude_env import ScriptedClient, reply, text, tool_use
from demo import many_concerns


def split_into(*ids: str):
    """The scripted reply to the split: one concern per claim id."""
    return reply("end_turn", text(json.dumps({"concerns": [{"request": f"Pay {i}", "expense_id": i} for i in ids]})))


PAY_BOTH = reply("tool_use", tool_use("t1", "approve_reimbursement", {"expense_id": "EX-204", "amount": 84.5}),
                 tool_use("t2", "approve_reimbursement", {"expense_id": "EX-215", "amount": 1240.0}))


class ConcernsTest(unittest.TestCase):
    def setUp(self):
        expenses.reset()

    def test_a_forgotten_claim_is_asked_for_again(self):
        client = ScriptedClient(many_concerns.SCRIPT)
        concerns, _, answer = handle(client, many_concerns.REQUEST)
        self.assertEqual(len(concerns), 4)
        self.assertIn("EX-211", client.requests[-1]["messages"][-2]["content"])  # before the last reply is added
        self.assertEqual(missing(concerns, answer), [])

    def test_one_blocked_payment_does_not_stop_the_rest(self):
        handle(ScriptedClient(many_concerns.SCRIPT), many_concerns.REQUEST)
        self.assertEqual([p["expense_id"] for p in expenses.PAYMENTS], ["EX-204"])
        self.assertEqual([t["expense_id"] for t in expenses.TICKETS], ["EX-215"])

    def test_a_claim_that_stays_missing_is_added_by_code(self):
        silent = reply("end_turn", text("All done."))
        _, _, answer = handle(ScriptedClient([split_into("EX-204"), silent, silent]), "Pay EX-204")
        self.assertIn("Not answered yet: EX-204", answer)

    def test_a_cut_off_run_still_reports_what_it_did(self):
        client = ScriptedClient([split_into("EX-204", "EX-215", "EX-211"), PAY_BOTH, reply("max_tokens")])
        self.assertEqual(handle(client, "Pay all three")[2],
                         "I couldn't finish this request. EX-204 is paid. EX-215 is with your manager, ticket M-001. "
                         "Not answered yet: EX-211.")

    def test_a_cut_off_second_try_still_reports_what_it_did(self):
        client = ScriptedClient([split_into("EX-204"), reply("end_turn", text("Hello!")), PAY_BOTH, reply("max_tokens")])
        self.assertEqual(handle(client, "Pay EX-204")[2],
                         "Hello! EX-204 is paid. EX-215 is with your manager, ticket M-001.")

    def test_if_the_split_fails_the_message_is_one_concern(self):
        self.assertEqual(split(ScriptedClient([reply("refusal")]), "Hello"), [{"request": "Hello", "expense_id": None}])


if __name__ == "__main__":
    unittest.main()
