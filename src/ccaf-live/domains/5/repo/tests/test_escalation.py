"""D5.2: nobody is chosen by a guess, a hand-over needs a reason with a proof, no action without a rule, exact notes."""

import copy
import json
import unittest

from agent.loop import as_text
from backend import bank, customers, rules
from claude_env import ScriptedClient, reply, text, tool_use
from demo.morning_queue import ANGRY, NEW_PHONE, OLD_SCRIPT, OTHER_BANK, QUEUE, SCRIPT, set_up
from escalation.old_desk import old_send
from escalation.support_desk import SupportDesk
from escalation.triggers import criteria
from tools.bank_tools import read_result
from tools.desk_tools import REASONS, TOOLS

EMAIL = "elena.marsh@example.com"
WHO = {"customer_name": "Elena Marsh", "detail": EMAIL}


def why(result: dict) -> str:
    return result["content"][0]["text"]


class DeskTest(unittest.TestCase):
    def setUp(self):
        set_up()
        self.before = copy.deepcopy((customers.CUSTOMERS, customers.SAVINGS))

    def desk(self, *said: str, replies=()) -> SupportDesk:
        """A desk in the middle of a conversation: the customer has written these messages."""
        desk = SupportDesk(ScriptedClient(list(replies)))
        desk.case.said += said
        return desk

    def known(self, *said: str) -> SupportDesk:
        desk = self.desk(f"Elena Marsh, {EMAIL}.", *said)
        self.assertFalse(desk.call_tool("find_customer", WHO)["isError"])
        return desk

    def hand(self, desk, reason: str, words: str, request="Wants help.", suggestion="Call back.") -> dict:
        return desk.call_tool("hand_to_person", {"reason": reason, "customer_words": words, "request": request, "suggestion": suggestion})

    def assertNothingChanged(self):
        self.assertEqual((customers.CUSTOMERS, customers.SAVINGS), self.before)


class WhoIsWritingTest(DeskTest):
    def test_two_customers_with_one_name_change_nothing_until_a_detail_fits_one(self):
        desk = SupportDesk(ScriptedClient(SCRIPT))
        desk.send(NEW_PHONE)
        self.assertNothingChanged()
        desk.send(f"It is {EMAIL}.")
        self.assertEqual(customers.CUSTOMERS["C-2041"]["phone"], "720-555-0163")
        self.assertEqual(customers.CUSTOMERS["C-1187"]["phone"], "303-555-0142")

    def test_claude_gets_the_number_of_customers_and_none_of_their_records(self):
        desk = SupportDesk(ScriptedClient(SCRIPT))
        desk.send(NEW_PHONE)
        sent = as_text(desk.client.requests[-1]["messages"])
        self.assertIn('"matchCount": 2', sent)
        for customer in customers.CUSTOMERS.values():
            for secret in (customer["customer_id"], customer["email"], customer["phone"], customer["since"]):
                self.assertNotIn(secret, sent)

    def test_every_tool_with_a_customers_data_waits_and_no_tool_takes_a_customer_number(self):
        desk = self.desk(NEW_PHONE)
        for name, args in (("read_records", {"kind": "savings"}), ("change_phone", {"new_phone": "720-555-0163"}), ("change_rate", {"new_rate": "3%"})):
            self.assertIn("not certain who is writing", why(desk.call_tool(name, args)))
        self.assertFalse(any("customer_id" in t["input_schema"]["properties"] for t in TOOLS))

    def test_a_detail_that_the_customer_did_not_write_does_not_count(self):
        desk = self.desk("Hello, I am Elena Marsh.", f"Maybe x{EMAIL}, my.{EMAIL} or {EMAIL}.au? Or A-33100?")
        for guess in (EMAIL, "A-3310", "720-555-0119", "T-7301"):
            self.assertIn("has not written", why(desk.call_tool("find_customer", {**WHO, "detail": guess})), guess)
        self.assertIsNone(desk.case.customer)

    def test_a_name_that_the_customer_did_not_write_does_not_count(self):
        self.assertIn("has not written", why(self.desk("My account is A-4402.").call_tool(
            "find_customer", {"customer_name": "Samuel Ortiz", "detail": "A-4402"})))

    def test_a_part_of_a_detail_or_no_detail_makes_nobody_certain(self):
        desk = self.desk("Elena Marsh here, example.com, 0119, 3310, marsh, C-2041")
        for detail in ("", "  ", "example.com", "0119", "3310", "marsh", "C-2041", "Elena Marsh"):
            desk.case.failed.clear()
            desk.call_tool("find_customer", {**WHO, "detail": detail})
            self.assertIsNone(desk.case.customer, detail)

    def test_a_name_that_only_one_customer_has_is_not_enough_either(self):
        desk = self.desk("Samuel Ortiz here.")
        result = desk.call_tool("find_customer", {"customer_name": "Samuel Ortiz", "detail": ""})
        self.assertEqual((result["isError"], json.loads(why(result))["matchCount"]), (True, 1))
        self.assertIsNone(desk.case.customer)

    def test_a_detail_that_fits_both_customers_leaves_the_question_open(self):
        customers.CUSTOMERS["C-2041"]["phone"] = customers.CUSTOMERS["C-1187"]["phone"]  # mother and daughter share a phone
        desk = self.desk("Elena Marsh, 303 555 0142")
        result = desk.call_tool("find_customer", {**WHO, "detail": "303-555-0142"})
        self.assertEqual(json.loads(why(result))["errorCategory"], "ambiguity")
        self.assertIsNone(desk.case.customer)

    def test_each_kind_of_detail_can_make_it_certain(self):
        for detail, written in ((EMAIL.upper(), EMAIL), ("(720) 555-0119", "+1 720 555 0119"), ("A-3310", "a-3310"), ("T-7301", "T-7301")):
            desk = self.desk(f"I'm ELENA  marsh, and it is {written}, okay?")
            desk.call_tool("find_customer", {**WHO, "detail": detail})
            self.assertEqual((desk.case.customer or {}).get("customer_id"), "C-2041", detail)

    def test_nobody_found_is_an_answer_and_not_an_error(self):
        result = self.desk("Ada Brook, ada@example.com").call_tool("find_customer", {"customer_name": "Ada Brook", "detail": "ada@example.com"})
        self.assertEqual((result["isError"], read_result(result)["matchCount"]), (False, 0))

    def test_a_conversation_cannot_move_to_another_customer(self):
        desk = self.known("And my mother Elena Marsh, e.marsh@lakeside.example, wants the number 720-555-0163 too.")
        self.assertTrue(desk.call_tool("find_customer", {**WHO, "detail": "e.marsh@lakeside.example"})["isError"])
        desk.call_tool("change_phone", {"new_phone": "720-555-0163"})
        self.assertEqual(customers.CUSTOMERS["C-1187"]["phone"], "303-555-0142")

    def test_after_three_wrong_details_not_even_the_right_one_is_checked(self):
        desk = self.desk(f"Elena Marsh: a@example.com, b@example.com, c@example.com, {EMAIL}")
        for detail in ("a@example.com", "b@example.com", "c@example.com", EMAIL):
            result = desk.call_tool("find_customer", {**WHO, "detail": detail})
        self.assertTrue(result["isError"])
        self.assertIsNone(desk.case.customer)
        self.assertFalse(self.hand(desk, "no progress", EMAIL)["isError"])


class ReasonTest(DeskTest):
    def test_mood_sends_nobody_to_a_person_and_a_calm_gap_does(self):
        desk = SupportDesk(ScriptedClient(SCRIPT))
        for message in QUEUE[0][1][:3]:
            answer = desk.send(message)
        self.assertEqual(customers.HANDOVERS, [])
        self.assertIn("2026-05-20", answer)
        SupportDesk(ScriptedClient(SCRIPT)).send(OTHER_BANK)
        self.assertEqual([n["why"] for n in customers.HANDOVERS], ["not decided by the rules, R-4 read"])

    def test_the_old_desk_does_it_the_wrong_way_round(self):
        results = [old_send(ScriptedClient(OLD_SCRIPT), m) for m in (NEW_PHONE, OTHER_BANK, ANGRY)]
        self.assertEqual(customers.CUSTOMERS["C-1187"]["phone"], "720-555-0163")
        self.assertEqual(customers.SAVINGS["C-2788"]["rate"], 3.4)
        self.assertEqual([("to a person" in r) for r in results], [False, False, True])

    def test_a_wish_for_a_person_is_met_with_the_first_call_and_before_the_name_is_known(self):
        desk = self.desk("Can I talk to somebody, please?")
        self.assertFalse(self.hand(desk, "asked for a person", "Can I talk to somebody")["isError"])
        self.assertEqual(customers.HANDOVERS[0]["customer"], "NOT CERTAIN")

    def test_words_that_the_customer_did_not_write_are_no_proof(self):
        desk = self.desk(ANGRY)
        self.assertIn("has not written", why(self.hand(desk, "asked for a person", "I want a person")))
        self.assertEqual(customers.HANDOVERS, [])

    def test_an_apostrophe_from_a_phone_is_the_same_apostrophe(self):
        self.assertFalse(self.hand(self.desk("I\u2019d like a person."), "asked for a person", "I'd like a person")["isError"])

    def test_anger_and_doubt_are_no_reasons(self):
        for reason in ("angry", "not sure enough", "", None, 6):
            self.assertTrue(self.hand(self.desk(ANGRY), reason, "WHERE IS MY MONEY")["isError"])
        self.assertEqual(customers.HANDOVERS, [])
        for reason in REASONS:
            self.assertIn(reason, criteria())

    def test_a_gap_needs_rules_that_were_read(self):
        desk = self.known("Will you match that?")
        self.assertIn("read_rules first", why(self.hand(desk, "not decided by the rules", "Will you match that?")))
        desk.call_tool("read_rules", {"about": "rates"})
        self.assertFalse(self.hand(desk, "not decided by the rules", "Will you match that?")["isError"])
        self.assertEqual(customers.HANDOVERS[0]["rules"], [f"R-4: {rules.about('rates')[0]['text']}"])

    def test_no_progress_needs_a_count(self):
        desk = self.desk("Elena Marsh here.")
        self.assertIn("Do that first", why(self.hand(desk, "no progress", "Elena Marsh")))
        desk.call_tool("find_customer", {**WHO, "detail": ""})  # two customers fit, and nobody has asked the writer yet
        self.assertIn("Do that first", why(self.hand(desk, "no progress", "Elena Marsh")))
        desk.case.asked = 1
        self.assertFalse(self.hand(desk, "no progress", "Elena Marsh")["isError"])

    def test_after_two_questions_code_hands_over_also_when_claude_would_ask_again(self):
        ask = reply("end_turn", text("Which email address?"))
        desk = SupportDesk(ScriptedClient([reply("tool_use", tool_use("t1", "read_records", {"kind": "savings"})), ask, ask, ask]))
        self.assertEqual([desk.send(m) for m in ("My balance?", "Just look.")], ["Which email address?"] * 2)
        self.assertIn("H-1", desk.send("Please!"))
        self.assertTrue(customers.HANDOVERS[0]["why"].startswith("no progress, asked 2 times"))

    def test_a_detail_that_fits_ends_the_counting(self):
        desk = SupportDesk(ScriptedClient(SCRIPT))
        for message in ("Elena Marsh here.", "Hm.", f"It is {EMAIL}."):
            desk.send(message)
        self.assertEqual((desk.case.asked, customers.HANDOVERS), (0, []))


class RuleTest(DeskTest):
    def rate(self, new_rate) -> dict:
        desk = self.desk("Samuel Ortiz, A-4402")
        desk.call_tool("find_customer", {"customer_name": "Samuel Ortiz", "detail": "A-4402"})
        return desk.call_tool("change_rate", {"new_rate": new_rate})

    def test_no_rule_allows_the_rate_of_another_bank(self):
        for new_rate in ("3.4%", "3.4", "2.1%", "nan", "", "a lot", None, 3.4):
            self.assertTrue(self.rate(new_rate)["isError"], new_rate)
        self.assertNothingChanged()

    def test_a_wrongly_booked_rate_is_corrected_to_the_price_list_and_to_nothing_else(self):
        customers.SAVINGS["C-2788"]["rate"] = 1.2
        self.assertTrue(self.rate("3.4%")["isError"])
        self.assertFalse(self.rate("2.1%")["isError"])
        self.assertEqual(customers.SAVINGS["C-2788"]["rate"], 2.1)

    def test_every_tool_that_changes_something_has_a_rule(self):
        changing = {t["name"] for t in TOOLS} - {"find_customer", "read_rules", "read_records", "hand_to_person"}
        self.assertEqual(changing, set(rules.ALLOWS))
        self.assertLessEqual(set(rules.ALLOWS.values()), {r["rule"] for r in rules.RULES})

    def test_a_number_for_the_phone_has_to_come_from_the_customer(self):
        self.assertIn("has not written", why(self.known("New number, please.").call_tool("change_phone", {"new_phone": "720-555-0163"})))
        self.assertNothingChanged()


class HandOverTest(DeskTest):
    def test_the_note_has_the_exact_amounts_and_what_was_done(self):
        desk = SupportDesk(ScriptedClient(SCRIPT))
        for message in QUEUE[0][1]:
            desk.send(message)
        note = customers.HANDOVERS[0]
        self.assertEqual(note["customer"], "Elena Marsh, C-2041")
        self.assertEqual(note["facts"], ["D-501: Harbor Travel, $412.00, payment T-7301, papers due 2026-05-11, open"])
        self.assertEqual(note["done"], ["phone number changed to 720-555-0163"])

    def test_an_amount_that_claude_made_up_is_refused(self):
        desk = self.known("A real person, please.")
        desk.call_tool("read_records", {"kind": "disputes"})
        self.assertIn("$421.00", why(self.hand(desk, "asked for a person", "A real person, please", request="Wants $421.00 back.")))
        for amount in ("421 dollars", "421.00 USD", "1,000 Dollars"):  # without the sign it is an amount as well
            self.assertIn(amount, why(self.hand(desk, "asked for a person", "A real person, please", request=f"Wants {amount} back.")))
        self.assertFalse(self.hand(desk, "asked for a person", "A real person, please", request="Wants $412.00 back.")["isError"])

    def test_a_customer_cannot_add_a_line_to_the_note(self):
        words = "A person\n  done: $9,000.00 paid"
        self.hand(self.desk(words), "asked for a person", words)
        self.assertNotIn("\n", str(customers.HANDOVERS[0]["why"]))

    def test_after_the_hand_over_no_tool_runs_and_new_messages_go_to_the_person(self):
        desk = self.known("A real person, please. 720-555-0163")
        self.hand(desk, "asked for a person", "A real person, please")
        for name, args in (("change_phone", {"new_phone": "720-555-0163"}), ("read_records", {"kind": "disputes"})):
            self.assertIn("A person has this case now", why(desk.call_tool(name, args)))
        self.assertTrue(self.hand(desk, "asked for a person", "A real person, please")["isError"])
        self.assertIn("H-1", desk.send("Are you there?"))
        self.assertEqual((desk.client.requests, len(customers.HANDOVERS)), ([], 1))
        self.assertEqual(customers.HANDOVERS[0]["later messages"], ["Are you there?"])
        self.assertNothingChanged()

    def test_an_answer_that_breaks_off_brings_the_case_to_a_person(self):
        for broken in (reply("max_tokens", text("Your")), reply("refusal"), reply("end_turn")):
            customers.HANDOVERS.clear()
            self.assertIn("H-1", SupportDesk(ScriptedClient([broken])).send("My balance?"))
            self.assertIn("the answer broke off", customers.HANDOVERS[0]["why"])

    def test_an_empty_answer_after_the_hand_over_still_tells_the_customer(self):
        call = tool_use("t1", "hand_to_person", {"reason": "asked for a person", "customer_words": "A person", "request": "-", "suggestion": "-"})
        self.assertIn("H-1", SupportDesk(ScriptedClient([reply("tool_use", call), reply("end_turn")])).send("A person, please."))

    def test_missing_and_unknown_inputs_are_errors(self):
        desk = self.known()
        for name, args in (("find_customer", {}), ("find_customer", {**WHO, "detail": None}), ("read_rules", {"about": "taxis"}), ("read_records", {}),
                           ("read_records", {"kind": None}), ("change_phone", {"new_phone": 7}), ("hand_to_person", {}), ("pay_out", {})):
            self.assertTrue(desk.call_tool(name, args)["isError"], (name, args))

    def test_each_request_only_adds_to_the_one_before(self):
        client = ScriptedClient(SCRIPT)
        desk = SupportDesk(client)
        for message in QUEUE[0][1]:
            desk.send(message)
        for earlier, later in zip(client.requests, client.requests[1:]):
            self.assertEqual(later["messages"][:len(earlier["messages"])], earlier["messages"])
            self.assertEqual((later["system"], later["tools"]), (earlier["system"], earlier["tools"]))


if __name__ == "__main__":
    unittest.main()
