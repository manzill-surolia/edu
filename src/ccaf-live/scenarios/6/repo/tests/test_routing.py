"""S6.6: thresholds per segment, contradictions to a person, no invoice posted twice, one path for all."""

import unittest

from claude_env import ScriptedClient, reply
from demo.records import record_replies
from documents.reader import read_document
from downstream.ledger import Ledger
from evals.labels import label
from review.calibration import calibrate, load_log, threshold
from review.routing import Router, process, reasons_to_review
from validation.retry import Checked


def sure(doc_id: str, total: float = 0.99) -> dict:
    return label(doc_id, confidence={"vendor": 0.99, "document_number": 0.99, "total": total})


class RoutingTest(unittest.TestCase):
    def setUp(self):
        self.limits = calibrate(load_log())
        self.router = Router(self.limits, Ledger())

    def test_the_weak_segment_gets_the_higher_threshold(self):
        self.assertGreater(self.limits["receipt", "total"], self.limits["invoice", "total"])

    def test_the_same_confidence_passes_for_an_invoice_and_not_for_a_receipt(self):
        self.assertEqual(reasons_to_review(sure("KB-2041", total=0.93), self.limits), [])
        self.assertTrue(reasons_to_review(sure("MC-2198", total=0.93), self.limits))

    def test_too_few_checked_values_mean_a_person_checks_all(self):
        self.assertIsNone(threshold([(0.99, True)] * 5))

    def test_a_record_that_contradicts_itself_goes_to_a_person_however_sure_claude_is(self):
        client = ScriptedClient(record_replies(sure("OT-530"), sure("OT-530")))
        process(client, self.router, "OT-530", read_document("OT-530"))
        self.assertEqual(self.router.queue[0]["reasons"], ["total: lines + tax = 188.00, but total is 198.00"])
        self.assertEqual(self.router.ledger.entries, {})

    def test_the_same_invoice_is_posted_once(self):
        for doc_id, vendor in (("KB-2041", "Kestrel Bearings Ltd"), ("KB-2041-resent", "KESTREL BEARINGS LTD.")):
            self.router.route(doc_id, Checked(sure("KB-2041") | {"vendor": vendor}, "passed the checks"), "")
        self.assertEqual(len(self.router.ledger.entries), 1)

    def test_an_unclear_or_other_currency_goes_to_a_person(self):
        for currency in ("unclear", "other"):
            record = sure("KB-2041") | {"currency": currency}
            self.assertEqual(reasons_to_review(record, self.limits), [f"currency is {currency}"])

    def test_the_first_accepted_record_of_each_type_is_kept_for_a_check(self):
        for doc_id in ("KB-2041", "MC-2198", "FP-118"):
            self.router.route(doc_id, Checked(sure(doc_id), "passed the checks"), "")
        self.assertEqual([s["doc_id"] for s in self.router.samples], ["KB-2041", "MC-2198"])

    def test_the_whole_path_from_document_to_ledger(self):
        wrong_first = sure("FP-118") | {"total": 90.0}
        client = ScriptedClient([*record_replies(wrong_first, sure("FP-118"), sure("GS-77")), reply("refusal")])
        for doc_id in ("FP-118", "GS-77", "KB-2041"):
            process(client, self.router, doc_id, read_document(doc_id))
        for request in client.requests:
            self.assertIn("<examples>", request["messages"][0]["content"])
        self.assertEqual([e["total"] for e in self.router.ledger.entries.values()], [108.0])  # after one retry
        self.assertEqual([(i["doc_id"], i["reasons"]) for i in self.router.queue], [
            ("GS-77", ["po_number: null, and the document mentions none"]), ("KB-2041", ["no record (refusal)"])])


if __name__ == "__main__":
    unittest.main()
