"""E1.2: the loop follows stop_reason and answers every tool call."""

import unittest

from agent.loop import MAX_ROUNDS, run_agent
from agent.wiring import agent_tools
from backend import expenses
from claude_env import ScriptedClient, reply, text, tool_use
from demo import loop_replies


def talk(script: list):
    client = ScriptedClient(script)
    return client, run_agent(client, [{"role": "user", "content": "Hello"}], agent_tools())


class LoopTest(unittest.TestCase):
    def setUp(self):
        expenses.reset()

    def test_text_next_to_a_tool_call_does_not_end_the_loop(self):
        _, run = talk(loop_replies.SCRIPT)
        self.assertEqual([c["name"] for c in run.calls], ["get_expense"] * 2 + ["approve_reimbursement"] * 2)
        self.assertEqual(run.stop_reason, "end_turn")

    def test_all_results_go_back_in_one_user_message(self):
        client, _ = talk(loop_replies.SCRIPT)
        results = client.requests[1]["messages"][2]  # the answer to the reply with two tool calls
        self.assertEqual(results["role"], "user")
        self.assertEqual([r["tool_use_id"] for r in results["content"]], ["t1", "t2"])

    def test_a_cut_off_reply_runs_no_tool_and_is_no_answer(self):
        for reason in ("max_tokens", "refusal"):
            _, run = talk([reply(reason, text("Paying it now."),
                                 tool_use("t", "approve_reimbursement", {"expense_id": "EX-204", "amount": 84.5}))])
            self.assertEqual((run.stop_reason, run.answer, run.calls), (reason, "", []))
        self.assertEqual(expenses.PAYMENTS, [])

    def test_a_run_that_never_ends_hits_the_safety_net(self):
        client, run = talk([reply("tool_use", tool_use("t", "get_expense", {"expense_id": "EX-204"}))] * 50)
        self.assertEqual((run.stop_reason, len(client.requests)), ("round_limit", MAX_ROUNDS))


if __name__ == "__main__":
    unittest.main()
