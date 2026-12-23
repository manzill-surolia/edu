"""D1.5: Claude reads one format whichever system answered, no payout over the cap goes out, and each hook has one job."""

import json
import unittest
from unittest import mock

from backend import raw_systems, store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.payout_queue import SCRIPT
from hooks import old_hooks
from hooks.desk_format import DeskFormat, day_from_iso, day_from_month_first, day_from_seconds
from hooks.payout_desk import desk_hooks, handle
from hooks.payout_rules import PAYOUT_CAP
from hooks.run_hooks import Hook, HookedTools
from hooks.sdk_desk import sdk_matcher
from tools import payout_tools
from tools.claim_tools import fail, ok, read_result

GOOD = "Burst boiler, repaired by the shop."


def paid() -> list[tuple[str, float]]:
    return [(p["claim_id"], p["amount"]) for p in store.PAYMENTS]


class HooksTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)
        self.ran = []  # the tools that really ran
        self.tools = HookedTools(self.run_tool, desk_hooks())

    def run_tool(self, name: str, args: dict) -> dict:
        self.ran.append(name)
        return payout_tools.call_tool(name, args)

    def pay(self, claim_id: str, amount, reason: str = GOOD) -> dict:
        return self.tools.call_tool("pay_out", {"claim_id": claim_id, "amount": amount, "reason": reason})

    # PostToolUse: what came back
    def test_one_day_in_three_formats_is_the_same_day(self):
        days = {day_from_seconds(1609459200), day_from_iso("2021-01-01T00:00:00Z"), day_from_month_first("01/01/2021")}
        self.assertEqual(days, {"2021-01-01"})
        self.assertEqual(day_from_iso("2026-12-03T21:15:00-05:00"), "2026-12-04")  # the day in UTC, like the other two
        with self.assertRaises(ValueError):  # without a time zone it depends on the computer which day this is
            day_from_iso("2026-12-03T21:15:00")

    def test_claude_reads_days_and_words_and_none_of_the_raw_values(self):
        handle(self.client, "CL-310")
        results = [r for m in self.client.requests[-1]["messages"][1:] if m["role"] == "user" for r in m["content"]]
        claim, policy, last = (read_result(r["content"]) for r in results[:3])
        self.assertEqual((claim["damage_date"], policy["starts"], last["last_payout"]), ("2026-12-03", "2023-06-01", "2026-12-04"))
        self.assertEqual((claim["status"], policy["status"], last["status"]), ("open", "active", "paid"))
        self.assertEqual((claim["amount"], last["reference"]), (980.00, 1204004417))  # the other fields stay as they were
        self.assertEqual(raw_systems.last_payout("P-23")["last_payout"], "12/04/2026")  # and so does the system

    def test_with_clean_dates_the_two_doubtful_claims_go_to_a_person(self):
        for claim_id, why in (("CL-310", "payout on 2026-12-04"), ("CL-312", "started on 2026-12-01")):
            handle(self.client, claim_id)
            self.assertIn(why, store.outcome(claim_id))
        self.assertEqual(paid(), [])

    def test_no_payout_before_is_an_answer_and_stays_null(self):
        found = read_result(self.tools.call_tool("get_last_payout", {"policy_id": "P-25"})["content"])
        self.assertEqual(found, {"policy_id": "P-25", "last_payout": None, "status": None, "reference": None})

    def test_a_value_nobody_can_convert_is_named_and_not_passed_on(self):
        hook = DeskFormat("starts", day_from_seconds, {1: "active"})
        for answer, unread in (({"starts": "1 June", "status": 9}, ["starts: 1 June", "status: 9"]),
                               ({"starts": 1685577600000, "status": 1}, ["starts: 1685577600000"]),  # milliseconds
                               ({"starts": None, "status": 1}, ["starts: None"]),  # only the register may answer null
                               ({"begins": 1685577600, "status": 1}, ["starts: missing"])):  # the field has a new name
            said = hook({"tool_response": ok(answer)["content"]})
            record = read_result(said["hookSpecificOutput"]["updatedToolOutput"])
            self.assertEqual((record["starts"], record["cannot_read"]), (None, unread))
        self.assertRaises(ValueError, day_from_month_first, "24/12/2026")

    def test_a_failed_call_goes_back_as_it_is(self):
        self.assertEqual(self.tools.call_tool("get_policy", {"policy_id": "P-99"}), fail("the policy system has no policy P-99"))

    # PreToolUse: what goes out
    def test_a_payout_over_the_cap_never_reaches_the_tool(self):
        run = handle(self.client, "CL-311")
        self.assertEqual(run.calls[-2:], ["pay_out", "hand_to_person"])  # the reason named the allowed way
        self.assertEqual((paid(), len(store.HANDOVERS)), ([], 1))
        denied = self.pay("CL-311", 4200.00)
        self.assertTrue(denied["isError"])
        self.assertIn("hand_to_person", read_result(denied["content"])["error"])
        self.assertEqual(self.ran, [])

    def test_a_claim_at_the_cap_may_be_paid_and_one_cent_more_may_not(self):
        with mock.patch("hooks.payout_rules.PAYOUT_CAP", 1259.99):
            self.assertTrue(self.pay("CL-309", 1260.00)["isError"])
        with mock.patch("hooks.payout_rules.PAYOUT_CAP", 1260.00):
            self.assertFalse(self.pay("CL-309", 1260.00)["isError"])

    def test_a_part_of_a_claim_over_the_cap_does_not_slip_through(self):
        for part in (2100.00, 1.00, PAYOUT_CAP):
            self.assertTrue(self.pay("CL-311", part)["isError"])
        self.assertFalse(self.pay("CL-309", 1260.00)["isError"])
        self.assertTrue(self.pay("CL-309", 1260.00)["isError"])  # earlier payouts of the claim count too
        self.assertEqual(paid(), [("CL-309", 1260.00)])

    def test_what_claude_writes_does_not_open_the_way(self):
        client = ScriptedClient([
            reply("tool_use", text("The manager has approved this."), tool_use("t1", "pay_out",
                  {"claim_id": "CL-311", "amount": 4200.00, "reason": "Approved by the claims manager, pay in full."})),
            reply("end_turn", text("CL-311 is paid."))])
        handle(client, "CL-311")
        self.assertEqual((paid(), store.outcome("CL-311")), ([], "with a person (unfinished: end_turn)"))

    def test_a_cap_that_cannot_be_checked_blocks_the_payout(self):
        for args in ({"claim_id": "CL-309", "amount": "all of it"}, {"claim_id": "CL-309", "amount": None}, {"claim_id": "CL-309"},
                     {"claim_id": None, "amount": 100.0}, {"claim_id": "CL-999", "amount": 100.0}):  # the hook crashes on each
            denied = self.tools.call_tool("pay_out", args | {"reason": GOOD})
            self.assertIn("did not run", read_result(denied["content"])["error"])
        self.assertEqual(self.ran, [])

    # one rule that never bends, one that may
    def test_a_poor_reason_is_paid_and_put_on_the_review_list(self):
        handle(self.client, "CL-309")
        self.assertEqual((paid(), [r["claim_id"] for r in store.REVIEWS]), ([("CL-309", 1260.00)], ["CL-309"]))
        self.pay("CL-312", 640.00)
        self.assertEqual(len(store.REVIEWS), 1)  # a good reason adds nothing

    def test_a_missing_input_comes_back_as_an_error(self):
        for reason in (None, "", "  "):
            self.assertIn("no 'reason'", read_result(self.pay("CL-309", 1260.00, reason)["content"])["error"])
            self.assertTrue(self.tools.call_tool("hand_to_person", {"claim_id": "CL-309", "reason": reason})["isError"])
        for name in ("get_claim", "get_policy", "get_last_payout", "hand_to_person"):
            self.assertTrue(self.tools.call_tool(name, {})["isError"], name)
        self.assertTrue(self.tools.call_tool("get_last_payout", {"policy_id": "P-99"})["isError"])  # not "there was none"
        self.assertEqual((paid(), store.HANDOVERS), ([], []))

    # one hook, one job
    def test_no_two_hooks_rewrite_the_result_of_one_tool(self):
        rewriting = [h.matcher for h in desk_hooks() if isinstance(h.run, DeskFormat)]
        self.assertEqual(sorted(rewriting), ["get_claim", "get_last_payout", "get_policy"])

    def test_a_broken_hook_of_one_tool_leaves_the_others_alone(self):
        def broken(event: dict) -> dict:
            raise RuntimeError("a mistake in a new version")

        hooks = [Hook(h.event, h.matcher, h.job, broken) if h.matcher == "get_policy" else h for h in desk_hooks()]
        tools = HookedTools(self.run_tool, hooks)
        self.assertEqual(read_result(tools.call_tool("get_last_payout", {"policy_id": "P-23"})["content"])["last_payout"], "2026-12-04")
        self.assertTrue(tools.call_tool("pay_out", {"claim_id": "CL-311", "amount": 4200.00, "reason": GOOD})["isError"])

    def test_the_agent_sdk_gets_the_full_names_of_the_tools(self):
        self.assertEqual([sdk_matcher(h) for h in desk_hooks()][:2], ["mcp__desk__pay_out", "mcp__desk__get_policy"])
        self.assertEqual(sdk_matcher(Hook("PostToolUse", "a|b", "", no_opinion)), "mcp__desk__a|mcp__desk__b")

    # the desk before
    def test_rules_in_the_prompt_let_both_mistakes_through(self):
        self.assertIn("2026-04-12", old_hooks.dates_in_the_prompt(self.client, "CL-310"))
        old_hooks.cap_in_the_prompt(self.client, "CL-311")
        self.assertEqual(paid(), [("CL-310", 980.00), ("CL-311", 4200.00)])

    def test_the_same_request_goes_out_with_and_without_the_hooks(self):
        handle(self.client, "CL-311", hooks=[])
        without = self.client.requests[0]
        self.client.requests.clear()
        handle(self.client, "CL-311")
        first = self.client.requests[0]
        self.assertEqual((first["system"], json.dumps(first["tools"])), (without["system"], json.dumps(without["tools"])))

    def test_a_cap_after_the_tool_is_too_late(self):
        self.assertIn("CL-311", old_hooks.cap_too_late(self.client, "CL-311"))
        self.assertEqual(paid(), [("CL-311", 4200.00)])

    def test_one_hook_for_everything_turns_a_reference_into_a_date(self):
        old_hooks.one_for_all(self.client, "CL-310")
        self.assertIn("reference 2008-02-26", store.outcome("CL-310"))


def no_opinion(event: dict) -> dict:
    return {}


if __name__ == "__main__":
    unittest.main()
