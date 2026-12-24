"""A few examples with reasons go behind the same words, and what they change is counted on cases they don't contain."""

import json
import tempfile
import unittest
from pathlib import Path

from backend import store
from backend.changes import FILES as CHANGES, diff_of
from backend.invoices import FILES, INVOICES as DOCUMENTS, NOT_TO_PAY, PRINTED, text_of
from backend.questions import QUESTIONS as ASKED
from claude_env import ScriptedClient, reply, text
from criteria.request import REPORT, findings_schema, for_claude, parts, without_notes
from criteria.score import score
from demo.example_day import SCRIPT
from examples.example_desk import CHANGE, TODAY, compare, file_record, read_post, review_change, wrong_fields
from examples.prompt import INVOICES, QUESTIONS, REVIEWS, borrowed, gaps, read_examples, with_examples
from examples.request import INVOICE_TASK, QUESTION_TASK, TOOLS, NoRecord, first_tool, read_record

HP = DOCUMENTS["HP-4417-pdf"]["right"]


class InvoicesTest(unittest.TestCase):
    def setUp(self):
        self.client = ScriptedClient(SCRIPT)
        self.before = read_post(self.client, INVOICE_TASK)
        self.waiting = list(store.HANDOVERS)
        self.after = read_post(self.client, with_examples(INVOICE_TASK, INVOICES))

    def test_only_the_examples_are_new(self):
        old, new = self.client.requests[:len(TODAY)], self.client.requests[len(TODAY):]
        for a, b in zip(old, new, strict=True):
            self.assertTrue(b["system"].startswith(a["system"]))
            self.assertEqual({k: v for k, v in a.items() if k != "system"}, {k: v for k, v in b.items() if k != "system"})
        self.assertEqual(len({r["system"] for r in new}), 1)  # one text for every document
        self.assertNotIn("<!--", new[0]["system"])  # the notes are for people
        self.assertNotIn("Who reads it", new[0]["system"])

    def test_three_documents_of_one_invoice_become_one_record(self):
        self.assertEqual([h["what"] for h in self.waiting], ["HP-4417-scan", "HP-4417-mail"])
        self.assertEqual([self.after[d] for d in TODAY[:3]], [HP] * 3)
        self.assertEqual([r["invoice_number"] for r in store.PAY_LIST], ["HP-4417", "0912", "77"])
        self.assertEqual(store.HANDOVERS, [])

    def test_what_is_still_wrong_is_counted_too(self):
        self.assertEqual((len(wrong_fields(self.before)), wrong_fields(self.after)), (5, [("QC-77", "total")]))
        self.assertEqual(compare(self.before, self.after)[-1], ("QC-77", "slip", ["invoice_date", "total"], ["total"]))
        self.assertEqual(len(compare(self.before, {"QC-77": self.after["QC-77"]})), 1)  # not read in one run: in neither count

    def test_without_its_example_a_mistake_is_back(self):
        whole = with_examples(INVOICE_TASK, INVOICES)
        start = whole.index('<example layout="scan"')
        less = whole[:start] + whole[whole.index("</example>", start) + len("</example>"):]
        self.assertEqual(len(read_examples(less)), 2)
        self.assertIn(("HP-4417-scan", "invoice_date"), wrong_fields(read_post(ScriptedClient(SCRIPT), less)))


class PayListTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.assertEqual(store.put_on_list(HP), "new")

    def test_one_invoice_is_never_on_the_list_twice(self):
        self.assertEqual(store.put_on_list({**HP, "supplier": " HARBOR  paper"}), "copy")
        for wrong in ({"supplier": "Harb0r Paper"}, {"invoice_number": "HP-44l7"}, {"invoice_date": "2026-03-11"}, {"total": 125.0},
                      {"invoice_date": "2026-03-11", "total": 125.0}):
            self.assertEqual(store.put_on_list(HP | wrong), "differs", wrong)
        self.assertEqual(store.PAY_LIST, [HP])

    def test_another_invoice_is_new(self):
        self.assertEqual(store.put_on_list({**HP, "invoice_number": "HP-4418", "total": 90.0}), "new")  # the same day
        self.assertEqual(store.put_on_list({**HP, "supplier": "Quick Courier", "total": 15.0}), "new")  # the same number

    def test_a_record_with_a_gap_goes_to_a_person(self):
        store.reset()
        for bad in ({"invoice_date": None}, {"supplier": "  "}, {"total": None}, {"invoice_date": "13.03.2026"},
                    {"invoice_date": "20260313"}, {"invoice_date": "2026-02-30"}):
            file_record("HP-4417-pdf", HP | bad)
        self.assertEqual((store.PAY_LIST, len(store.HANDOVERS)), ([], 6))


class UnfinishedTest(unittest.TestCase):
    def test_a_reply_that_broke_off_is_no_record(self):
        whole = json.dumps(HP)
        for bad in (reply("max_tokens", text(whole)), reply("refusal"), reply("end_turn"), reply("end_turn", text("Here it is:")),
                    reply("end_turn", text("null")), reply("end_turn", text('{"supplier": "Harbor Paper"}')),
                    reply("end_turn", text(json.dumps({**HP, "total": "1250"}))), reply("end_turn", text(json.dumps({**HP, "total": True})))):
            with self.assertRaises(NoRecord):
                read_record(bad)
        self.assertEqual(read_record(reply("end_turn", text(whole))), HP)
        read = read_post(ScriptedClient([reply("refusal"), *SCRIPT]), INVOICE_TASK)
        self.assertNotIn("HP-4417-pdf", read)
        self.assertEqual(store.HANDOVERS[0], {"what": "HP-4417-pdf", "reason": "no record: refusal"})

    def test_a_review_that_broke_off_is_no_empty_review(self):
        store.reset()
        self.assertIsNone(review_change(ScriptedClient([reply("max_tokens")]), for_claude()))
        self.assertNotIn(CHANGE, store.COMMENTS)
        self.assertEqual(store.HANDOVERS[0]["what"], CHANGE)

    def test_an_unknown_document_is_an_error(self):
        for wrong in ("HP-9999", "", None):
            with self.assertRaises(LookupError):
                text_of(wrong)


class ReviewAndQuestionsTest(unittest.TestCase):
    def test_fewer_false_positives_and_no_problem_lost(self):
        old = score({CHANGE: review_change(ScriptedClient(SCRIPT), for_claude())})
        new = score({CHANGE: review_change(ScriptedClient(SCRIPT), with_examples(for_claude(), REVIEWS))})
        self.assertEqual((old.posted, len(old.no_problem), len(old.missed)), (3, 2, 1))
        self.assertEqual((new.posted, len(new.no_problem), len(new.missed), new.right_level), (2, 0, 0, 2))

    def test_the_question_gets_the_tool_that_a_person_would_use(self):
        def right(system):
            return [first_tool(ScriptedClient(SCRIPT), q, system) == tool for q, tool in ASKED.items()]
        self.assertEqual(right(QUESTION_TASK), [False, True, False, True])
        self.assertEqual(right(with_examples(QUESTION_TASK, QUESTIONS)), [True] * 4)
        self.assertEqual(first_tool(ScriptedClient([reply("end_turn", text("read_ledger"))]), "Is it paid?", QUESTION_TASK), "no tool (end_turn)")


class ExamplesTest(unittest.TestCase):
    def test_no_example_comes_from_a_case_we_compare_on(self):
        cases = {INVOICES: [text_of(d) for d in FILES], REVIEWS: ["\n".join(x[1:] for x in diff_of(pr).splitlines()) for pr in CHANGES],
                 QUESTIONS: list(ASKED)}
        for path, tested in cases.items():
            self.assertEqual(borrowed(read_examples(without_notes(path)), tested), [], path.name)
        copied = read_examples(f'<example shows="x"><invoice>\n{text_of("NL-0912")}\n</invoice></example>')
        self.assertGreater(len(borrowed(copied, cases[INVOICES])), 5)

    def test_every_answer_has_the_form_we_want_back(self):
        for e in read_examples(without_notes(INVOICES)):
            self.assertNotIn(None, read_record(reply("end_turn", text(e.answer))).values())
        found = [json.loads(e.answer)["findings"] for e in read_examples(without_notes(REVIEWS))]
        self.assertEqual([len(f) for f in found], [1, 0, 1])  # one of them shows code that is fine
        finding = findings_schema(list(parts(for_claude())[REPORT]))["properties"]["findings"]["items"]
        for f in (f for one in found for f in one):
            self.assertEqual(list(f), finding["required"])
            self.assertIn(f["category"], finding["properties"]["category"]["enum"])
        self.assertEqual({e.answer for e in read_examples(without_notes(QUESTIONS))}, {t["name"] for t in TOOLS})

    def test_an_example_with_a_gap_stops_the_run(self):
        whole = without_notes(INVOICES)
        self.assertEqual(gaps(whole), [])
        self.assertEqual(gaps("Go by the reasons."), ["there is no example"])
        self.assertIn("an <example> is not closed", gaps(whole.replace("</example>\n</examples>", "</examples>")))
        first = whole[whole.index("<why>"):whole.index("</why>") + len("</why>")]
        with tempfile.TemporaryDirectory() as folder:
            half = Path(folder) / "half.md"
            half.write_text(whole.replace(first, "<why> </why>"), encoding="utf-8")
            self.assertEqual(gaps(without_notes(half)), ["example 1 has no why"])
            with self.assertRaises(SystemExit):
                with_examples(INVOICE_TASK, half)

    def test_every_document_was_read_by_a_person(self):
        self.assertEqual(set(DOCUMENTS) | set(NOT_TO_PAY), set(FILES))
        self.assertEqual(set(PRINTED), set(FILES))


if __name__ == "__main__":
    unittest.main()
