"""C1.2: clear descriptions send a one-order request to the one-order tool, and the waste of a wrong pick is counted.

The picks are scripted (demo/scripted_claude.py), so these tests hold the code: what is sent, run, returned and counted."""

import json
import unittest

from agent.loop import run_agent
from agent.prompts import EXAMPLES, system_prompt
from backend import store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.scripted_claude import scripted_claude
from evals.compare import CUSTOMER, REQUESTS, SETUPS, try_request
from mcp_server.lookups import call_tool, orders_in
from mcp_server.order_tools import AFTER, BEFORE, MANY, ONE

VAGUE, CLEAR, GUIDED = SETUPS


def try_it(item: dict, setup: tuple):
    client = ScriptedClient([scripted_claude] * 5)
    return try_request(client, item, setup[1], setup[2]), client


def without_words(tool: dict) -> dict:
    """A definition with every description taken out."""
    fields = {k: {"type": v["type"]} for k, v in tool["input_schema"]["properties"].items()}
    return {"name": tool["name"], "input_schema": tool["input_schema"] | {"properties": fields}}


class OrderLookupTest(unittest.TestCase):
    def test_only_the_words_differ_between_before_and_after(self):
        self.assertEqual([without_words(t) for t in BEFORE], [without_words(t) for t in AFTER])
        self.assertEqual(VAGUE[2], CLEAR[2])  # same prompt
        self.assertEqual(CLEAR[1], GUIDED[1])  # same tools

    def test_the_history_returns_far_more_and_no_tracking_number(self):
        one = call_tool(ONE, {"verified_customer_id": CUSTOMER, "order_id": "O-13072"})
        many = call_tool(MANY, {"verified_customer_id": CUSTOMER})
        self.assertEqual((orders_in(one), orders_in(many)), (1, 25))
        self.assertIn("tracking_number", one["content"][0]["text"])
        self.assertNotIn("tracking_number", many["content"][0]["text"])
        half_year = call_tool(MANY, {"verified_customer_id": CUSTOMER, "limit_months": 6})
        self.assertEqual(orders_in(half_year), 12)
        self.assertEqual(sum(o["customer_id"] == CUSTOMER for o in store.ORDERS.values()), 30)
        self.assertIn("last 12 months", AFTER[1]["description"])  # 25 of 30: the description has to say which

    def test_a_bad_call_comes_back_as_an_error_result(self):
        for name, args in [(ONE, {"verified_customer_id": CUSTOMER}),  # no order number
                           (ONE, {"verified_customer_id": CUSTOMER, "order_id": "O-13050"}),  # another customer's
                           (MANY, {"verified_customer_id": CUSTOMER, "limit_months": -1}), ("lookup", {})]:
            result = call_tool(name, args)
            self.assertTrue(result["isError"], args)
            self.assertEqual(orders_in(result), 0)

    def test_a_request_with_an_order_number(self):
        item = REQUESTS[0]
        vague, _ = try_it(item, VAGUE)
        clear, client = try_it(item, CLEAR)
        self.assertEqual((vague.run.calls, vague.orders, vague.right), ([MANY], 25, False))
        self.assertEqual((clear.run.calls, clear.orders, clear.right), ([ONE], 1, True))
        self.assertLess(clear.size, vague.size / 5)
        self.assertEqual(client.requests[0]["tools"], AFTER)  # the descriptions really went out
        back = client.requests[1]["messages"][2]["content"][0]
        self.assertEqual((back["tool_use_id"], json.loads(back["content"][0]["text"])["order_id"]), ("t1", "O-13072"))

    def test_a_list_request_still_gets_the_list(self):
        for setup in SETUPS:
            done, _ = try_it(REQUESTS[2], setup)
            self.assertEqual((done.run.calls, done.orders, done.right), ([MANY], 12, True), setup[0])

    def test_no_number_and_no_list_means_no_call(self):
        done, _ = try_it(REQUESTS[4], GUIDED)
        self.assertEqual((done.run.calls, done.orders, done.right), ([], 0, True))
        self.assertIn("order number", done.run.answer)

    def test_a_second_call_or_a_cut_off_run_is_not_right(self):
        ids = {"verified_customer_id": CUSTOMER}
        both = ScriptedClient([reply("tool_use", tool_use("a", ONE, ids | {"order_id": "O-13072"}), tool_use("b", MANY, ids)),
                               reply("end_turn", text("It is on its way."))])
        done = try_request(both, REQUESTS[0], AFTER, CLEAR[2])
        self.assertEqual((done.orders, done.right), (26, False))
        cut = run_agent(ScriptedClient([reply("max_tokens", text("Your"))]), "Hello", system="", tools=AFTER, call_tool=call_tool)
        self.assertFalse(cut.finished)

    def test_no_labelled_request_is_in_the_prompt(self):
        read = system_prompt(CUSTOMER, guided=True) + json.dumps(AFTER)
        for item in REQUESTS:  # or the comparison would only test copying
            self.assertNotIn(item["request"], read)
        self.assertEqual({item["tool"] for item in REQUESTS}, {ONE, MANY, None})  # every rule of the tree is tried
        self.assertEqual(len(EXAMPLES), 3)


if __name__ == "__main__":
    unittest.main()
