"""D1.1: stop_reason ends the loop, results stay in the history, Claude picks the tools, the limit is a safety net."""

import unittest

from backend import store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.claims_desk import SCRIPT
from loop import old_loops
from loop.agent_loop import MAX_ROUNDS, process_claim, run_agent
from tools import claim_tools


def paid(claim_id: str) -> list[float]:
    return [p["amount"] for p in store.PAYMENTS if p["claim_id"] == claim_id]


class LoopTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)

    def test_end_turn_ends_the_run_so_a_claim_is_paid_once(self):
        run = process_claim(self.client, "CL-301")
        self.assertTrue(run.finished)
        self.assertNotIn("completed", run.answer.lower())  # the word the old loop waits for never comes
        self.assertEqual(paid("CL-301"), [1840.00])

    def test_a_loop_that_reads_the_words_pays_twice(self):
        old_loops.reads_the_words(self.client, "CL-301")
        self.assertEqual(paid("CL-301"), [1840.00, 1840.00])

    def test_text_next_to_a_tool_call_does_not_end_the_run(self):
        client = ScriptedClient([
            reply("tool_use", text("All completed."), tool_use("t1", "route_for_payment",
                  {"claim_id": "CL-304", "amount": 140.0, "tier": "standard", "approved_by": None})),
            reply("end_turn", text("CL-304 is with payment."))])
        run = process_claim(client, "CL-304")
        self.assertEqual((run.rounds, paid("CL-304")), (2, [140.00]))

    def test_each_request_carries_the_reply_and_the_results_before_it(self):
        client = ScriptedClient([
            reply("tool_use", tool_use("t1", "read_claim", {"claim_id": "CL-303"}), tool_use("t2", "check_fund", {"fund": "gold"})),
            reply("end_turn", text("I need a person for this."))])
        run = process_claim(client, "CL-303")
        _, asked, answered = client.requests[1]["messages"][:3]
        self.assertEqual([b.id for b in asked["content"]], ["t1", "t2"])
        self.assertEqual(answered["role"], "user")  # both results in one user message
        self.assertEqual([(r["tool_use_id"], r["is_error"]) for r in answered["content"]], [("t1", False), ("t2", True)])
        self.assertEqual(run.calls, ["read_claim", "check_fund"])

    def test_a_second_run_can_go_on_from_the_history_of_the_first(self):
        first = process_claim(self.client, "CL-301")
        before = list(first.messages)
        self.assertEqual(before[-1]["role"], "assistant")  # the answer is in the history too
        client = ScriptedClient([reply("end_turn", text("It was $1,840.00."))])
        second = run_agent(client, "How much was it?", system="", tools=[], call_tool=None, history=first.messages)
        self.assertEqual(second.messages[:len(before)], before)
        self.assertEqual(first.messages, before)  # the first run's own history has not changed

    def test_without_the_results_claude_reads_the_same_claim_again(self):
        old_loops.forgets_results(self.client, "CL-301")
        self.assertEqual([len(r["messages"]) for r in self.client.requests], [1] * 5)
        self.assertEqual(store.outcome("CL-301"), "not decided")

    def test_every_claim_takes_its_own_path(self):
        self.assertEqual(process_claim(self.client, "CL-304").calls, ["read_claim", "route_for_payment"])
        self.assertEqual(process_claim(self.client, "CL-302").calls, ["read_claim", "check_policy", "hand_to_person"])
        self.assertEqual(paid("CL-302"), [])

    def test_a_fixed_order_pays_a_claim_nobody_could_check(self):
        old_loops.fixed_order(self.client, "CL-302")
        self.assertEqual(paid("CL-302"), [620.00])

    def test_a_long_claim_ends_by_itself_and_not_at_a_low_limit(self):
        old_loops.stops_at_five(self.client, "CL-303")
        self.assertEqual([h["reason"] for h in store.HANDOVERS], ["unfinished: round limit"])
        store.reset()
        run = process_claim(self.client, "CL-303")
        self.assertEqual((run.stopped_by, run.rounds, store.HANDOVERS), ("end_turn", 6, []))
        self.assertEqual(store.PAYMENTS[0]["approved_by"], "Dana Cole")

    def test_a_run_that_never_ends_goes_to_a_person(self):
        again = reply("tool_use", tool_use("t", "read_claim", {"claim_id": "CL-301"}))
        run = process_claim(ScriptedClient([again] * 50), "CL-301")
        self.assertEqual((run.finished, run.rounds), (False, MAX_ROUNDS))
        self.assertEqual(store.outcome("CL-301"), "with a person (unfinished: round limit)")

    def test_a_cut_off_reply_pays_nothing(self):
        cut = reply("max_tokens", tool_use("t1", "route_for_payment",
                    {"claim_id": "CL-301", "amount": 1840.0, "tier": "standard", "approved_by": None}))
        run = process_claim(ScriptedClient([cut]), "CL-301")
        self.assertFalse(run.finished)
        self.assertEqual(paid("CL-301"), [])
        self.assertEqual([h["claim_id"] for h in store.HANDOVERS], ["CL-301"])

    def test_a_run_that_ends_without_a_decision_goes_to_a_person(self):
        for last in (reply("end_turn", text("I need a person for this.")), reply("end_turn")):
            store.reset()
            run = process_claim(ScriptedClient([last]), "CL-301")
            self.assertTrue(run.finished)
            self.assertEqual(store.outcome("CL-301"), "with a person (the run ended without a decision)")

    def test_a_missing_text_comes_back_as_an_error(self):
        for reason in (None, "", "  ", ["x"]):
            self.assertTrue(claim_tools.call_tool("hand_to_person", {"claim_id": "CL-301", "reason": reason})["isError"])
            self.assertTrue(claim_tools.call_tool("check_policy", {"policy_id": reason, "damage": "water", "amount": 1})["isError"])
        self.assertEqual(store.HANDOVERS, [])


if __name__ == "__main__":
    unittest.main()
