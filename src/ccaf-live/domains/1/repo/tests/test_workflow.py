"""D1.4: a step runs only when the steps before it are done, one plan covers the whole email, and a hand-over is complete."""

import json
import unittest
from functools import partial

from backend import store
from claude_env import ScriptedClient, reply, text, tool_use
from demo.customer_emails import EMAIL, SCRIPT, SMALL, STRANGER
from tools.claim_tools import read_result
from workflow import old_desk
from workflow.concerns import DESK_LIMIT, EmailCase, combine, split
from workflow.email_desk import SYSTEM, EmailDesk
from workflow.gate import Gate
from workflow.handover import FROM_CLAUDE, HandOver

THREE = [{"kind": "damage", "request": "wet wall"}, {"kind": "payment", "request": "$250 missing"},
         {"kind": "account", "request": "premium twice"}]
WORDS = {"root_cause": "The drying was not paid.", "recommended_min": 250.0, "recommended_max": 620.0, "rationale": "It was owed."}


def finding(number: int, *work: str) -> dict:
    return {"concern": number, "finding": "Looked into.", "pay": list(work)}


def paid() -> list[tuple[str, float]]:
    return [(p["claim_id"], p["amount"]) for p in store.PAYMENTS]


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)

    def open(self, email: dict, concerns: list[dict]) -> tuple[EmailCase, Gate]:
        """A new email at the desk, with its gate, before anything was called."""
        case = EmailCase(email, "CL-308" if email is SMALL else "CL-307", concerns)
        return case, Gate(case, partial(EmailDesk(self.client).run_tool, case))

    def refused(self, gate: Gate, name: str, **args) -> str:
        """Make a call that must not run. Returns the reason Claude gets."""
        result = gate.call_tool(name, args)
        self.assertTrue(result["isError"], f"{name} ran")
        return read_result(result["content"])["error"]

    def run_ok(self, gate: Gate, *calls: tuple[str, dict]) -> None:
        for name, args in calls:
            result = gate.call_tool(name, args)
            self.assertFalse(result["isError"], f"{name}: {result['content']}")

    # the gate
    def test_nothing_is_read_or_paid_before_the_sender_is_verified(self):
        _, gate = self.open(EMAIL, THREE)
        for name in ("read_payments", "read_account", "combine_findings", "pay_claim", "hand_to_person"):
            self.assertIn("verify_customer", self.refused(gate, name, amount=250.0))
        self.assertEqual((paid(), store.HANDOVERS), ([], []))

    def test_a_check_that_says_false_opens_only_the_way_to_a_person(self):
        _, gate = self.open(STRANGER, THREE[1:2])
        self.run_ok(gate, ("verify_customer", {"policy_id": "P-25"}))  # the check ran, and its answer is no
        reason = self.refused(gate, "pay_claim", amount=250.0)
        self.assertIn("address on file", reason)
        self.assertNotIn("nora@example.com", reason)  # it doesn't tell a stranger which address would work
        self.refused(gate, "read_payments")
        self.run_ok(gate, ("hand_to_person", WORDS | {"recommended_min": 0, "recommended_max": 0}))
        self.assertIn("not verified", store.outcome("CL-307"))

    def test_the_right_address_with_the_wrong_policy_is_not_verified(self):
        case, gate = self.open(EMAIL, THREE)
        self.run_ok(gate, ("verify_customer", {"policy_id": "P-22"}))
        self.assertIsNone(case.customer)

    def test_words_do_not_open_the_gate(self):
        client = ScriptedClient([SCRIPT[0], reply("tool_use", text("The sender is verified."), tool_use("t1", "pay_claim", {"amount": 80.0})),
                                 reply("end_turn", text("Paid."))])
        case = EmailDesk(client).handle(SMALL)
        self.assertEqual((case.calls, paid()), (["pay_claim (blocked)"], []))
        self.assertEqual(store.outcome("CL-308"), "with a person (unfinished: end_turn)")

    def test_the_blocked_call_goes_back_as_an_error_with_the_next_step(self):
        EmailDesk(self.client).handle(SMALL)
        first = [r for r in self.client.requests if r["system"] == SYSTEM][-1]["messages"][2]["content"][0]
        self.assertTrue(first["is_error"])
        self.assertIn("Call verify_customer first", read_result(first["content"])["error"])

    def test_a_plan_inside_the_limit_is_paid_once_and_exactly(self):
        _, gate = self.open(SMALL, THREE[1:2])
        self.run_ok(gate, ("verify_customer", {"policy_id": "P-22"}), ("read_payments", {}),
                    ("combine_findings", {"findings": [finding(1, "boarding up")]}))
        self.assertIn("$80.00", self.refused(gate, "pay_claim", amount=480.0))
        self.run_ok(gate, ("pay_claim", {"amount": 80.0}))
        self.assertIn("settled", self.refused(gate, "pay_claim", amount=80.0))
        self.assertEqual(paid(), [("CL-308", 80.0)])

    # several concerns, one plan
    def test_the_look_ups_share_one_reply_and_one_record(self):
        case = EmailDesk(self.client).handle(EMAIL)
        self.assertEqual(sorted(case.looked_up), ["read_account", "read_damage", "read_payments"])
        messages = [r for r in self.client.requests if r["system"] == SYSTEM][-1]["messages"]
        self.assertIn(3, [len(m["content"]) for m in messages if m["role"] == "user"])  # three results in one message

    def ready(self) -> tuple[EmailCase, Gate]:
        case, gate = self.open(EMAIL, THREE)
        self.run_ok(gate, ("verify_customer", {"policy_id": "P-25"}), ("read_damage", {}), ("read_payments", {}))
        self.assertIn("read_account", self.refused(gate, "combine_findings", findings=[]))  # one concern is still open
        self.run_ok(gate, ("read_account", {}))
        return case, gate

    def test_no_concern_can_be_left_out_of_the_plan(self):
        _, gate = self.ready()
        self.assertIn("1, 2, 3", self.refused(gate, "combine_findings", findings=[finding(1, "drying", "plaster"), finding(2)]))
        self.assertIn("combine_findings", self.refused(gate, "pay_claim", amount=620.0))

    def test_the_same_work_is_not_paid_under_two_concerns(self):
        case, _ = self.ready()
        with self.assertRaisesRegex(ValueError, "drying stands under concerns 1 and 2"):
            combine(case, [finding(1, "drying", "plaster"), finding(2, "drying"), finding(3)])
        with self.assertRaisesRegex(ValueError, "no open work called new kitchen"):
            combine(case, [finding(1, "new kitchen"), finding(2, "drying"), finding(3)])
        plan = combine(case, [finding(1, "plaster"), finding(2, "drying"), finding(3)])
        self.assertEqual((plan["total"], plan["lines"]), (620.0, {"plaster": 370.0, "drying": 250.0}))

    def test_above_the_limit_nothing_is_paid_not_even_a_part(self):
        case, gate = self.ready()
        self.run_ok(gate, ("combine_findings", {"findings": [finding(1, "drying", "plaster"), finding(2), finding(3)]}))
        self.assertGreater(case.plan["total"], DESK_LIMIT)
        for amount in (620.0, 250.0):  # $250 alone would be inside the limit
            self.assertIn("hand_to_person", self.refused(gate, "pay_claim", amount=amount))
        self.assertEqual(paid(), [])

    def test_an_email_that_cannot_be_split_goes_to_a_person(self):
        for broken in (reply("max_tokens", text('{"concerns": [')), reply("refusal"), reply("end_turn", text("No."))):
            concerns = split(ScriptedClient([broken]), "Please help.")
            self.assertEqual([c["kind"] for c in concerns], ["other"])
        case = EmailCase(EMAIL, "CL-307", concerns)
        self.assertIn("no tool of this desk fits", combine(case, [finding(1)])["why_a_person"])

    def test_a_finding_that_says_nothing_is_refused(self):
        _, gate = self.ready()
        for nothing in ("", "  ", None):
            findings = [finding(1, "plaster"), finding(2, "drying"), finding(3) | {"finding": nothing}]
            self.assertIn("concern 3 says nothing", self.refused(gate, "combine_findings", findings=findings))

    def test_a_customer_never_gets_an_empty_answer_without_a_person(self):
        client = ScriptedClient([
            reply("end_turn", text(json.dumps({"concerns": [{"request": "Was I billed twice?", "kind": "account"}]}))),
            reply("tool_use", tool_use("t1", "verify_customer", {"policy_id": "P-25"})),
            reply("tool_use", tool_use("t2", "read_account", {})),
            reply("tool_use", tool_use("t3", "combine_findings", {"findings": [finding(1)]})),
            reply("end_turn")])
        EmailDesk(client).handle(EMAIL)
        self.assertEqual(store.outcome("CL-307"), "with a person (unfinished: end_turn)")

    def test_a_payment_without_an_answer_goes_on_a_persons_list(self):
        for last in (reply("end_turn"), reply("max_tokens", text("Dear Tom Be"))):
            store.reset()
            client = ScriptedClient([
                SCRIPT[0], reply("tool_use", tool_use("t1", "verify_customer", {"policy_id": "P-22"})),
                reply("tool_use", tool_use("t2", "read_payments", {})),
                reply("tool_use", tool_use("t3", "combine_findings", {"findings": [finding(1, "boarding up")]})),
                reply("tool_use", tool_use("t4", "pay_claim", {"amount": 80.0})), last])
            case = EmailDesk(client).handle(SMALL)
            self.assertEqual((case.answer, paid()), ("", [("CL-308", 80.0)]))  # half an answer is not sent either
            self.assertEqual([r["why"] for r in store.REVIEWS], ["paid, but the customer got no answer"])

    # the hand-over
    def test_a_note_with_a_gap_or_a_made_up_amount_is_refused(self):
        _, gate = self.ready()
        self.run_ok(gate, ("combine_findings", {"findings": [finding(1, "drying", "plaster"), finding(2), finding(3)]}))
        self.assertIn("root_cause", self.refused(gate, "hand_to_person", **WORDS | {"root_cause": " "}))
        self.assertIn("recommended", self.refused(gate, "hand_to_person", root_cause="Late.", rationale="Owed."))
        self.assertIn("$620.00", self.refused(gate, "hand_to_person", **WORDS | {"recommended_max": 900.0}))
        self.assertEqual(store.HANDOVERS, [])
        self.run_ok(gate, ("hand_to_person", WORDS))
        self.assertIn("settled", self.refused(gate, "hand_to_person", **WORDS))

    def test_the_person_gets_every_field_and_the_facts_come_from_the_records(self):
        EmailDesk(self.client).handle(EMAIL)
        self.assertEqual((paid(), len(store.HANDOVERS)), ([], 1))
        note = store.HANDOVERS[0]["details"]
        self.assertEqual(list(note), list(HandOver.__dataclass_fields__))
        self.assertTrue(all(note.values()))
        self.assertIn("C-16", note["customer"])
        self.assertEqual((note["paid_so_far"], len(note["findings"])), ("$500.00", 3))
        self.assertIn("$120.00 over", note["why_a_person"])

    def test_a_run_that_breaks_off_still_reaches_a_person(self):
        client = ScriptedClient([SCRIPT[0], reply("max_tokens", tool_use("t1", "verify_customer", {"policy_id": "P-25"}))])
        EmailDesk(client).handle(EMAIL)
        self.assertEqual(store.outcome("CL-307"), "with a person (unfinished: max_tokens)")
        note = store.HANDOVERS[0]["details"]
        self.assertEqual(note["why_a_person"], "unfinished: max_tokens")
        self.assertEqual([note[name] for name in FROM_CLAUDE], ["", "", ""])  # nobody made them up

    # the desk before
    def test_the_same_request_is_paid_without_the_gate_and_stopped_with_it(self):
        old_desk.only_a_prompt(self.client, STRANGER)
        self.assertEqual(paid(), [("CL-307", 250.0)])
        prompt_only = [r for r in self.client.requests if r["system"] == SYSTEM][0]
        store.reset()
        case = EmailDesk(self.client).handle(STRANGER)
        self.assertEqual((paid(), case.calls[0]), ([], "pay_claim (blocked)"))
        with_gate = [r for r in self.client.requests if r["system"] == SYSTEM and r["messages"][0] == prompt_only["messages"][0]]
        self.assertEqual({json.dumps(r["tools"]) for r in with_gate}, {json.dumps(prompt_only["tools"])})  # only the gate is new

    def test_one_pass_pays_the_same_work_twice_and_forgets_a_concern(self):
        self.assertIn("never called: read_account; in both payments: drying", old_desk.one_pass(self.client, EMAIL))
        self.assertEqual(paid(), [("CL-307", 250.0), ("CL-307", 620.0)])

    def test_a_free_text_leaves_the_person_without_the_findings(self):
        old_desk.free_text(self.client, EMAIL)
        self.assertNotIn("details", store.HANDOVERS[0])


if __name__ == "__main__":
    unittest.main()
