"""D2.2: every failure has the right category, only a transient one is repeated, nothing is paid twice, and the right team
takes over. Claude's part is scripted, so these tests hold the code: the tools, the repeats, the tickets and the money."""

import json
import unittest

from backend import outages, payouts, store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.payout_requests import ALL_AT_ONCE, BANK_DOWN, FAILURES, REQUESTS, scripted_claude
from descriptions.check import check_tools, pulls
from descriptions.lookups import read_result
from errors import payout_tools
from errors.failures import Category
from errors.old_payout import OldDesk, old_call_tool
from errors.payout_desk import JOB, SYSTEM, answer, plan_trouble
from errors.payout_tools import TOOLS, call_tool
from errors.recovery import MOVES, NO_ERROR, TRIES, Recovery

DELAY = {"claim_id": "TC-127", "amount": 90}  # Aisha Rahman, C-43
SUITCASE = {"claim_id": "TC-118", "amount": 565}  # Ines Duarte, C-41
WRIST = {"claim_id": "TC-125", "amount": 300}  # also hers


def pay(args: dict, customer_id: str) -> dict:
    return read_result(call_tool("send_payout", args, customer_id))


def paid() -> list[tuple]:
    return [(p["claim_id"], p["amount"]) for p in payouts.PAYOUTS]


def teams() -> list[str]:
    return [t["team"] for t in payouts.TICKETS]


def talk(item: dict) -> Recovery:
    """A customer's messages, answered by the scripted stand-in."""
    plan_trouble(item)
    client, desk, history = ScriptedClient([scripted_claude] * 20), Recovery(item["customer"]), []
    for says in filter(None, (item["says"], item.get("then"))):
        history = answer(client, desk, says, history=history).messages
    return desk


class Fresh(unittest.TestCase):
    def setUp(self):
        store.reset()


class ToolTest(Fresh):
    def test_every_failure_has_its_category_and_the_old_error_has_none(self):
        for item in FAILURES:
            store.reset()
            plan_trouble(item)
            result = call_tool("send_payout", item["args"], item["customer"])
            error = read_result(result)
            self.assertTrue(result["isError"], item["what"])
            self.assertEqual((error["errorCategory"], error["isRetryable"]), (item["category"], item["again"]), item["what"])
            self.assertTrue(error["user_message"] and error["system_message"] and error["attempted_action"])
            self.assertEqual(payouts.PAYOUTS, [])
            plan_trouble(item)
            self.assertEqual(read_result(old_call_tool("send_payout", item["args"], item["customer"])), {"error": "Operation failed"})

    def test_wrong_input_never_crashes_and_never_reaches_the_bank(self):
        for args in [None, [], {}, {"claim_id": None, "amount": None}, DELAY | {"amount": "ninety"}, DELAY | {"amount": True},
                     DELAY | {"amount": 0}, DELAY | {"amount": -5}, DELAY | {"amount": float("nan")}, DELAY | {"amount": 10**400},
                     DELAY | {"customer_id": "C-41"}, DELAY | {"claim_id": ["TC-127"]}, DELAY | {"claim_id": "TC-999"}]:
            for name in ("send_payout", "refund"):
                self.assertEqual(read_result(call_tool(name, args, "C-43"))["errorCategory"], "validation", args)
        for since in (None, "", "1 December", "2026-02-31"):  # a day that doesn't exist would find "nothing"
            self.assertEqual(read_result(call_tool("find_claims", {"since": since}, "C-43"))["errorCategory"], "validation")
        self.assertEqual((payouts.BOOKED, payouts.OPEN), ({}, {}))

    def test_an_empty_list_is_an_answer_and_an_outage_is_not(self):
        nothing = call_tool("find_claims", {"since": "2026-12-01"}, "C-41")
        self.assertEqual((nothing["isError"], read_result(nothing)["claims"]), (False, []))
        outages.NEXT["claims"].append("no answer")
        down = call_tool("find_claims", {"since": "2026-12-01"}, "C-41")
        self.assertEqual((down["isError"], read_result(down)["errorCategory"]), (True, "transient"))
        self.assertNotIn("claims", read_result(down))

    def test_a_claim_of_someone_else_looks_like_one_that_does_not_exist(self):
        other, none = (pay({"claim_id": c, "amount": 90}, "C-43") for c in ("TC-118", "TC-999"))
        for field in ("errorCategory", "user_message", "system_message"):
            self.assertEqual(other[field].replace("TC-118", "TC-999"), none[field])

    def test_a_locked_account_shows_and_pays_nothing(self):
        for name, args in (("find_claims", {"since": "2026-01-01"}), ("send_payout", {"claim_id": "TC-121", "amount": 1})):
            error = read_result(call_tool(name, args, "C-42"))
            self.assertEqual(error["errorCategory"], "permission")
            self.assertNotIn("laptop", json.dumps(error))
        self.assertEqual(pay(DELAY, "C-99")["errorCategory"], "permission")  # an account nobody knows is not open either

    def test_the_weekly_limit_holds_for_parts_and_for_several_claims(self):
        self.assertEqual(pay(SUITCASE, "C-41")["partial_results"], {"available_now": 500.0})
        self.assertEqual(pay(SUITCASE | {"amount": 300}, "C-41")["still_payable"], 265.0)
        refused = pay(WRIST, "C-41")
        self.assertEqual((refused["errorCategory"], refused["partial_results"]), ("business", {"available_now": 200.0}))
        self.assertEqual(pay(WRIST | {"amount": 200}, "C-41")["amount"], 200)
        used_up = pay(SUITCASE | {"amount": 1}, "C-41")
        self.assertEqual((used_up["errorCategory"], len(used_up["suggested_alternatives"])), ("business", 1))  # only a person is left
        self.assertEqual(paid(), [("TC-118", 300), ("TC-125", 200)])

    def test_a_claim_is_never_paid_twice_or_above_what_the_policy_pays(self):
        self.assertEqual(pay(DELAY | {"amount": 91}, "C-43")["partial_results"], {"payable": 90.0})
        pay(DELAY, "C-43")
        self.assertEqual(pay(DELAY, "C-43")["errorCategory"], "business")
        self.assertEqual(paid(), [("TC-127", 90)])

    def test_after_a_lost_answer_the_money_counts_as_out(self):
        outages.NEXT["bank"].append("no answer")
        self.assertTrue(pay(SUITCASE | {"amount": 400}, "C-41")["isRetryable"])
        self.assertEqual(pay(WRIST, "C-41")["partial_results"], {"available_now": 100.0})  # not 500: 400 may be out
        other_amount = pay(SUITCASE | {"amount": 100}, "C-41")
        self.assertEqual((other_amount["errorCategory"], other_amount["isRetryable"]), ("transient", False))
        pay(SUITCASE | {"amount": 400}, "C-41")
        self.assertEqual((paid(), len(payouts.BOOKED), payouts.OPEN), ([("TC-118", 400)], 1, {}))

    def test_a_fault_in_our_own_code_is_an_error_without_details(self):
        payout_tools.HANDLERS["find_claims"], kept = (lambda *_, **__: {}["secret"]), payout_tools.HANDLERS["find_claims"]
        self.addCleanup(payout_tools.HANDLERS.update, {"find_claims": kept})
        error = read_result(call_tool("find_claims", {"since": "2026-01-01"}, "C-41"))
        self.assertEqual((error["errorCategory"], error["isRetryable"]), ("unknown", False))
        self.assertNotIn("secret", json.dumps(error))


class RecoveryTest(Fresh):
    def test_only_a_transient_error_is_repeated_and_the_money_goes_out_once(self):
        for item in FAILURES:
            store.reset()
            plan_trouble(item)
            waits, lines = [], []
            Recovery(item["customer"], log=lines.append, wait=waits.append).call_tool("send_payout", item["args"])
            self.assertEqual(len(waits), 1 if item["again"] else 0, item["what"])
            self.assertEqual(len(payouts.BOOKED), 1 if item["again"] else 0, item["what"])

    def test_after_three_tries_the_error_says_no_more_and_the_tool_is_not_run_again(self):
        plan_trouble(BANK_DOWN)
        waits = []
        desk = Recovery("C-43", wait=waits.append)
        error = read_result(desk.call_tool("send_payout", DELAY))
        self.assertEqual((error["errorCategory"], error["isRetryable"], waits), ("transient", False, [1, 2]))
        left = len(outages.NEXT["bank"])
        self.assertEqual(read_result(desk.call_tool("send_payout", DELAY)), error)
        self.assertEqual((left, len(outages.NEXT["bank"])), (9 - TRIES, left))

    def test_each_category_goes_to_its_own_team(self):
        for item, team in ((REQUESTS["locked"], "security team"), (ALL_AT_ONCE, "claims manager"), (BANK_DOWN, "payments team")):
            store.reset()
            talk(item)
            self.assertEqual((teams(), paid()), ([team], []))
            self.assertTrue(payouts.TICKETS[0]["what_happened"] and payouts.TICKETS[0]["attempted_action"])

    def test_two_errors_in_one_message_reach_two_teams(self):
        desk = Recovery("C-41")
        outages.NEXT["bank"].extend(["503"] * TRIES)
        desk.call_tool("send_payout", WRIST)  # transient, given up
        desk.call_tool("send_payout", SUITCASE)  # business, and it came last
        team = read_result(desk.call_tool("escalate_request", {"claim_id": "TC-125", "note": "No answer from the bank."}))["team"]
        desk.close(finished=True)
        self.assertEqual((team, teams()), ("payments team", ["payments team"]))  # the limit is the customer's choice

    def test_a_locked_account_is_one_ticket_however_many_calls_failed(self):
        desk = Recovery("C-42")
        desk.call_tool("find_claims", {"since": "2026-01-01"})
        desk.call_tool("send_payout", {"claim_id": "TC-121", "amount": 1})
        for claim_id in ("TC-121", "none"):
            desk.call_tool("escalate_request", {"claim_id": claim_id, "note": "Locked."})
        desk.close(finished=True)
        self.assertEqual(teams(), ["security team"])

    def test_what_needs_a_person_gets_a_ticket_even_when_claude_opens_none(self):
        silent = [reply("tool_use", tool_use("a", "send_payout", {"claim_id": "TC-121", "amount": 1})), reply("end_turn", text("Sorry."))]
        answer(ScriptedClient(silent), Recovery("C-42"), "Please pay out my claim TC-121.")
        self.assertEqual(teams(), ["security team"])

    def test_a_reply_that_is_cut_off_is_no_answer_and_goes_to_a_person(self):
        run = answer(ScriptedClient([reply("max_tokens", text("Your mon"))]), Recovery("C-43"), "Please pay out my claim TC-127.")
        self.assertEqual((run.answer, teams()), ("A colleague will write to you.", [NO_ERROR]))

    def test_a_ticket_needs_a_note_and_an_error_that_is_solved_is_forgotten(self):
        desk = Recovery("C-43")
        self.assertTrue(desk.call_tool("escalate_request", {"claim_id": "TC-127", "note": " "})["isError"])
        desk.call_tool("send_payout", DELAY | {"amount": 100})  # more than the policy pays
        desk.call_tool("send_payout", DELAY)
        desk.close(finished=True)
        self.assertEqual((desk.unsolved, teams(), paid()), ({}, [], [("TC-127", 90)]))


class DeskTest(Fresh):
    def test_the_old_desk_gives_every_message_to_the_same_people(self):
        for item in REQUESTS.values():
            plan_trouble(item)
            answer(ScriptedClient([scripted_claude] * 9), OldDesk(item["customer"]), item["says"], system=JOB)
        self.assertEqual((teams(), paid()), (["claims team"] * 4, []))

    def test_today_one_of_the_same_four_messages_needs_a_person(self):
        for item in REQUESTS.values():
            talk(item)
        self.assertEqual((teams(), paid()), (["security team"], [("TC-127", 90), ("TC-118", 500)]))

    def test_the_second_message_goes_out_with_the_whole_conversation(self):
        client, desk = ScriptedClient([scripted_claude] * 9), Recovery("C-41")
        first = answer(client, desk, REQUESTS["over the limit"]["says"])
        answer(client, desk, REQUESTS["over the limit"]["then"], history=first.messages)
        before, after = client.requests[2], client.requests[3]
        self.assertEqual((before["system"], before["tools"]), (after["system"], after["tools"]))
        self.assertEqual(after["messages"][:len(first.messages)], first.messages)

    def test_the_prompt_says_what_to_do_for_every_category_and_pulls_to_no_tool(self):
        self.assertEqual(set(MOVES), set(Category))
        for category in Category:
            self.assertIn(f"- {category.value}: ", SYSTEM)
        self.assertEqual(pulls(SYSTEM, TOOLS), [])

    def test_the_descriptions_keep_their_promises(self):
        self.assertEqual(check_tools(TOOLS, Recovery("C-43").call_tool), [])


if __name__ == "__main__":
    unittest.main()
