"""S6.4: retry what a retry can fix, and nothing else."""

import unittest

from claude_env import ScriptedClient, reply
from demo.records import record_replies
from documents.reader import read_document
from evals.labels import label
from validation.retry import extract_checked
from validation.rules import validate


def check(doc_id: str, *records: dict):
    client = ScriptedClient(record_replies(*records))
    return client, extract_checked(client, read_document(doc_id))


class RetryTest(unittest.TestCase):
    def test_the_retry_holds_the_document_the_failed_record_and_the_errors(self):
        client, done = check("FP-118", label("FP-118", total=90.0), label("FP-118"))
        retry = client.requests[1]["messages"][0]["content"]
        for part in (read_document("FP-118"), '"total": 90.0', "lines + tax = 108.00, but total is 90.00"):
            self.assertIn(part, retry)
        self.assertEqual((done.problems, done.retries), ([], 1))

    def test_a_value_the_document_never_had_is_not_retried(self):
        client, done = check("GS-77", label("GS-77"))
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(done.problems, ["po_number: null, and the document mentions none"])

    def test_the_same_errors_twice_go_to_a_person(self):
        _, done = check("OT-530", label("OT-530"), label("OT-530"))
        self.assertEqual((len(done.problems), done.retries), (1, 1))

    def test_a_number_changed_to_make_the_sum_work_is_caught(self):
        fixable, _ = validate(label("OT-530", total=188.0), read_document("OT-530"))
        self.assertEqual(fixable, ["amount 188.00 is not in the document"])

    def test_a_line_changed_to_make_the_sum_work_is_caught(self):
        record = label("OT-530")
        record["lines"][1].update(unit_price=30.0, amount=30.0)  # the document says 20
        self.assertEqual(validate(record, read_document("OT-530"))[0], ["amount 30.00 is not in the document"])

    def test_a_receipt_needs_no_po_number(self):
        self.assertEqual(validate(label("MC-2198"), read_document("MC-2198")), ([], []))

    def test_a_po_box_is_not_a_purchase_order(self):
        fixable, _ = validate(label("GS-77"), read_document("GS-77") + "\nPO Box 12, Leeds")
        self.assertEqual(fixable, [])

    def test_a_retry_without_an_answer_keeps_the_first_record_for_the_person(self):
        client = ScriptedClient([*record_replies(label("OT-530")), reply("refusal")])
        done = extract_checked(client, read_document("OT-530"))
        self.assertEqual(done.record, label("OT-530"))
        self.assertIn("no record (refusal)", done.problems)

    def test_a_date_in_another_format_is_fixable(self):
        fixable, _ = validate(label("KB-2041", due_date="12 Dec 2026"), read_document("KB-2041"))
        self.assertEqual(len(fixable), 1)


if __name__ == "__main__":
    unittest.main()
