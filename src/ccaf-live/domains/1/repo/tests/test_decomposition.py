"""D1.6: the job decides the shape, every document gets a call of its own, and a finding can change the plan."""

import json
import unittest

from backend import audit_files, store
from claude_env import ScriptedClient, reply, text, tool_use
from decomposition import old_desk
from decomposition.audit_desk import JOBS, Job, handle, shape_of
from decomposition.file_review import ACROSS, BETWEEN, INSIDE, ONE_DOCUMENT, FileReview, waiting
from decomposition.open_question import ENOUGH, QUESTION_ID, Investigation
from demo.audit_jobs import SCRIPT, scripted_claude
from tools.claim_tools import read_result

CHAIN, QUESTION, SMALL = JOBS
DOCUMENTS = audit_files.claim_file("CL-306")["documents"]
CLAIMS, INVOICES, TWICE, STORM = ({"kind": "water", "what": "claims"}, {"kind": "water", "what": "invoices"},
                                  {"kind": "water", "what": "paid_twice"}, {"kind": "storm", "what": "claims"})


def point(document: str, line: int, against: str | None = None) -> dict:
    return {"document": document, "against": against, "what": "?", "line": line}


class DecompositionTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)

    # the shape
    def test_the_steps_decide_the_shape_and_not_the_size(self):
        self.assertEqual([shape_of(job)[0] for job in JOBS], ["chain", "adaptive plan", "single pass"])
        huge = Job("CL-306", "check 400 files for the same two things", True, ("inside", "between"))
        tiny = Job("Q-2", "why was one letter sent twice?", False)
        self.assertEqual((shape_of(huge)[0], shape_of(tiny)[0]), ("chain", "adaptive plan"))

    def test_a_small_job_takes_one_call(self):
        audit = handle(self.client, SMALL)
        self.assertEqual((audit["calls"], len(self.client.requests), audit["waits"]), (1, 1, 0.0))

    # the chain
    def test_each_document_is_alone_in_its_request_and_gets_the_same_instructions(self):
        handle(self.client, CHAIN)
        first = [r for r in self.client.requests if r["system"] == ONE_DOCUMENT]
        self.assertEqual(len(first), len(DOCUMENTS))
        self.assertEqual(len({json.dumps(r["output_config"]) for r in first}), 1)
        for request, name in zip(first, DOCUMENTS):
            self.assertEqual(len(request["messages"]), 1)
            there = [other for other in DOCUMENTS if f"{other}: " in request["messages"][0]["content"]]
            self.assertEqual(there, [name])

    def test_the_same_line_is_asked_about_on_every_invoice(self):
        handle(self.client, CHAIN)
        self.assertIn("asked about on INV-1, INV-4, INV-5; passed on none", old_desk.same_line("CL-306"))

    def test_the_pass_between_documents_gets_the_linked_facts_and_no_points(self):
        review = FileReview(self.client, "CL-306")
        review.run(across=True)
        last = self.client.requests[-1]
        self.assertEqual(last["system"], ACROSS)
        self.assertNotIn("without the number of hours", last["messages"][0]["content"])
        self.assertEqual({f["document"] for facts in json.loads(last["messages"][0]["content"]).values() for f in facts}, set(DOCUMENTS))
        self.assertEqual([(p["document"], p["against"]) for p in review.points if p["against"]],
                         [("INV-2", "STATEMENT"), ("INV-3", "REPORT")])

    def test_a_subject_of_one_document_is_not_linked(self):
        review = FileReview(self.client, "CL-306")
        review.facts = [{"document": "REPORT", "about": "ovens", "says": "2 ovens", "line": 1},
                        {"document": "REPORT", "about": "ovens", "says": "1 works", "line": 1},
                        {"document": "REPORT", "about": "floor", "says": "60", "line": 2},
                        {"document": "INV-4", "about": "floor", "says": "60", "line": 2}]
        self.assertEqual(list(review.links()), ["floor"])

    def test_a_document_that_could_not_be_read_waits_and_does_not_pass(self):
        for broken in (reply("max_tokens", text('{"points": []')), reply("refusal"), reply("end_turn"), reply("end_turn", text("Fine.")),
                       reply("end_turn", text('{"points": null, "facts": []}')), reply("schema_enforcement_failed", text('{"points": [], "facts": []}'))):
            store.reset()
            review = FileReview(ScriptedClient([broken, *SCRIPT]), "CL-304")
            self.assertEqual(review.run(across=False)["waits"], 140.00)
            self.assertEqual(review.points[0]["what"], "not read yet")

    def test_a_statement_nobody_could_read_holds_every_invoice(self):
        review = FileReview(ScriptedClient([reply("refusal"), *SCRIPT]), "CL-306")
        self.assertEqual(review.run(across=True)["waits"], 38000.00)  # INV-2 looks fine without the day of the damage

    def test_without_the_last_pass_the_whole_claim_waits(self):
        def only_the_first(**request):
            return reply("refusal") if request["system"] == ACROSS else scripted_claude(**request)

        audit = FileReview(ScriptedClient([only_the_first] * 8), "CL-306").run(across=True)
        self.assertEqual(audit["waits"], 38000.00)

    def test_a_document_without_facts_was_not_compared_so_it_waits(self):
        def silent_on_the_tiles(**request):
            if "INV-4: " in request["messages"][0]["content"]:
                return reply("end_turn", text(json.dumps({"points": [], "facts": []})))
            return scripted_claude(**request)

        review = FileReview(ScriptedClient([silent_on_the_tiles] * 8), "CL-306")
        review.run(across=True)
        self.assertEqual([p["document"] for p in review.points if "not compared" in p["what"]], ["INV-4"])
        self.assertGreaterEqual(waiting(DOCUMENTS, [p for p in review.points if p["document"] == "INV-4"]), 6800.00)

    def test_the_money_that_waits(self):
        self.assertEqual(waiting(DOCUMENTS, []), 0.0)
        self.assertEqual(waiting(DOCUMENTS, [point("INV-1", 3), point("INV-1", 3)]), 1400.00)  # one line, once
        self.assertEqual(waiting(DOCUMENTS, [point("INV-2", 1, "STATEMENT"), point("INV-2", 3)]), 3200.00)  # the whole document, once
        self.assertEqual(waiting(DOCUMENTS, [point("INV-1", 99)]), 3800.00)  # no such line: rather too much than too little
        self.assertEqual(waiting(DOCUMENTS, [point("REPORT", 1, "INV-3")]), 20020.00)  # named the other way round
        self.assertEqual(waiting(DOCUMENTS, [point("STATEMENT", 1, "REPORT")]), 0.0)  # two documents without an amount

    # the adaptive plan
    def test_a_finding_brings_steps_that_were_in_no_plan_before(self):
        desk = Investigation(self.client)
        desk.run()
        self.assertEqual([plan[0] for plan in desk.plans], [("water", "claims"), ("water", "invoices"), ("water", "paid_twice")])
        self.assertNotIn(("water", "paid_twice"), desk.plans[0] + desk.plans[1])

    def test_the_work_ends_when_enough_is_explained_and_not_when_the_plan_is_empty(self):
        handle(self.client, QUESTION)
        audit = store.AUDITS[QUESTION_ID]
        self.assertGreaterEqual(audit["explained"], ENOUGH)
        self.assertEqual(audit["not_done"], ["storm claims"])
        self.assertIn("paid twice", audit["cause"])

    def desk_with(self, *steps: dict) -> Investigation:
        desk = Investigation(self.client)
        self.assertFalse(desk.call_tool("write_plan", {"steps": list(steps), "because": "a first guess"})["isError"])
        return desk

    def refused(self, desk: Investigation, name: str, args: dict) -> str:
        result = desk.call_tool(name, args)
        self.assertTrue(result["isError"], f"{name} {args} ran")
        return read_result(result["content"])["error"]

    def test_only_a_look_up_on_the_plan_runs(self):
        self.assertIn("not on the plan", self.refused(Investigation(self.client), "compare_months", CLAIMS))
        desk = self.desk_with(CLAIMS)
        self.assertIn("not on the plan", self.refused(desk, "compare_months", TWICE))
        self.assertFalse(desk.call_tool("compare_months", CLAIMS)["isError"])
        self.assertEqual(list(desk.found), [("water", "claims")])

    def test_a_cause_below_the_goal_is_refused_however_sure_it_sounds(self):
        desk = self.desk_with(CLAIMS, STORM)
        self.assertIn("explain 0%", self.refused(desk, "report_cause", {"cause": "It was the storm, no doubt."}))
        for step in (CLAIMS, STORM):
            desk.call_tool("compare_months", step)
        self.assertIn("80% is needed", self.refused(desk, "report_cause", {"cause": "It was the storm."}))
        self.assertEqual(store.AUDITS, {})

    def test_a_look_up_that_is_done_twice_counts_once(self):
        desk = self.desk_with(CLAIMS, CLAIMS)
        desk.call_tool("compare_months", CLAIMS)
        self.assertIn("it is done", self.refused(desk, "compare_months", CLAIMS))
        desk.call_tool("write_plan", {"steps": [CLAIMS], "because": "once more"})
        self.refused(desk, "compare_months", CLAIMS)
        self.assertAlmostEqual(desk.explained(), 1400 / 36000)

    def test_the_cause_is_filed_once_with_the_look_ups_as_evidence(self):
        desk = self.desk_with(TWICE)
        desk.call_tool("compare_months", TWICE)
        self.assertFalse(desk.call_tool("report_cause", {"cause": "Two payments for 22 claims."})["isError"])
        self.assertIn("filed already", self.refused(desk, "report_cause", {"cause": "No, the storm."}))
        audit = store.AUDITS[QUESTION_ID]
        self.assertEqual((audit["cause"], [e["november"] for e in audit["evidence"]]), ("Two payments for 22 claims.", [22]))

    def test_a_run_that_breaks_off_leaves_no_cause_not_even_an_old_one(self):
        handle(self.client, QUESTION)
        for last in (reply("max_tokens"), reply("refusal"), reply("end_turn", text("It was the storm."))):
            handle(ScriptedClient([reply("tool_use", tool_use("t1", "write_plan", {"steps": [STORM], "because": "the storm"})), last]), QUESTION)
            audit = store.AUDITS[QUESTION_ID]
            self.assertEqual((audit["cause"], audit["not_done"]), (None, ["storm claims"]))

    def test_inputs_that_are_missing_or_wrong_come_back_as_errors(self):
        desk = self.desk_with(CLAIMS)
        for name, args in (("write_plan", {}), ("write_plan", {"steps": None, "because": "x"}), ("write_plan", {"steps": [None], "because": "x"}),
                           ("write_plan", {"steps": [{"kind": "water"}], "because": "x"}), ("write_plan", {"steps": [CLAIMS], "because": None}),
                           ("write_plan", {"steps": [{"kind": "fire", "what": "claims"}], "because": "x"}),
                           ("write_plan", {"steps": [{"kind": ["water"], "what": "claims"}], "because": "x"}),
                           ("compare_months", {}), ("compare_months", {"kind": None, "what": None}), ("report_cause", {}),
                           ("report_cause", {"cause": None}), ("report_cause", {"cause": " "}), ("read_mind", {})):
            self.refused(desk, name, args)
        self.assertEqual((desk.open, desk.found, store.AUDITS), ([("water", "claims")], {}, {}))

    def test_the_look_ups_explain_every_dollar_of_the_rise_once(self):
        for kind, rise in audit_files.rise_by_kind().items():
            self.assertAlmostEqual(sum(audit_files.compare(kind, what)["explains"] for what in audit_files.LOOK_UPS), rise)

    # the desk before
    def test_one_request_for_everything_passes_what_it_questions_elsewhere(self):
        self.assertIn("asked about on INV-1; passed on INV-4, INV-5", old_desk.all_at_once(self.client, "CL-306"))
        self.assertEqual([p for p in store.AUDITS["CL-306"]["points"] if p["against"]], [])
        self.assertIn(INSIDE, self.client.requests[0]["system"])  # the same instructions as today, only not split
        self.assertIn(BETWEEN, self.client.requests[0]["system"])

    def test_a_fixed_plan_does_all_its_steps_and_finds_no_cause(self):
        old_desk.fixed_plan(self.client)
        audit = store.AUDITS[QUESTION_ID]
        self.assertEqual((audit["cause"], audit["not_done"], len(audit["evidence"])), (None, [], 3))
        self.assertLess(audit["explained"], ENOUGH)

    def test_the_invoices_of_a_claim_file_add_up_to_the_claim(self):
        for claim_id, cover in audit_files.CLAIM_FILES.items():
            total = sum(amount or 0 for document in cover["documents"].values() for amount in audit_files.amounts(document).values())
            self.assertEqual(total, store.claim(claim_id)["amount"])


if __name__ == "__main__":
    unittest.main()
