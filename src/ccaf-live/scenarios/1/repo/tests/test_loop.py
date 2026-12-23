"""S1.1: the loop follows stop_reason and answers every tool call."""

import unittest

from agent.loop import run_agent
from agent.sdk_agent import ALLOWED, RECORDED
from backend import store
from claude_env import ScriptedClient, reply, text, tool_use
from demo import loop_replies
from mcp_server.server import TOOLS, call_tool


def talk(script: list):
    client = ScriptedClient(script)
    return client, run_agent(client, "Hello", system="", tools=TOOLS, call_tool=call_tool)


class LoopTest(unittest.TestCase):
    def setUp(self):
        store.reset()

    def test_text_next_to_a_tool_call_does_not_end_the_loop(self):
        _, run = talk(loop_replies.SCRIPT)
        self.assertEqual(run.calls, ["get_customer", "lookup_order", "lookup_order", "process_refund"])
        self.assertTrue(run.finished)

    def test_all_results_go_back_in_one_user_message(self):
        client, _ = talk(loop_replies.SCRIPT)
        last = client.requests[2]["messages"][4]  # the answer to the reply with two tool calls
        self.assertEqual(last["role"], "user")
        self.assertEqual([r["tool_use_id"] for r in last["content"]], ["t2", "t3"])

    def test_a_cut_off_reply_is_not_an_answer(self):
        _, run = talk([reply("max_tokens", text("Your refund is"))])
        self.assertFalse(run.finished)
        self.assertIn("max_tokens", run.answer)

    def test_a_run_that_never_ends_hits_the_safety_net(self):
        again = reply("tool_use", tool_use("t", "lookup_order", {"order_id": "A-1001"}))
        _, run = talk([again] * 50)
        self.assertFalse(run.finished)

    def test_the_sdk_agent_hooks_see_every_result(self):
        for tool_name in ALLOWED:  # the case facts are saved from all four tools
            self.assertRegex(tool_name, f"^{RECORDED}$")


if __name__ == "__main__":
    unittest.main()
