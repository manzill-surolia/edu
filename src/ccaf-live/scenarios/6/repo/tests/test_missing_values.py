"""S6.2: the open schema accepts every true answer; the closed one forces an invented value."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from jsonschema import Draft202012Validator

from claude_env import ScriptedClient, reply, text
from demo.missing_replies import DOCS, SCRIPT
from evals.labels import LABELS, label
from extraction.extract import MAX_TRIES
from extraction.missing_values import CLOSED_TOOL, main, next_actions, refused_fields
from schemas.tools import RECORD_TOOL


class MissingValuesTest(unittest.TestCase):
    def test_the_closed_schema_refuses_a_true_null(self):
        self.assertIn("due_date", refused_fields(CLOSED_TOOL, label("BS-440")))

    def test_the_open_schema_accepts_every_label(self):
        for doc_id, record in LABELS.items():
            errors = list(Draft202012Validator(RECORD_TOOL["input_schema"]).iter_errors(record))
            self.assertEqual(errors, [], doc_id)

    def test_other_and_unclear_lead_to_their_own_action(self):
        self.assertIn("doc_type: other (pro forma invoice), don't pay it", next_actions(label("BS-440")))
        self.assertIn("currency: unclear, ask a person", next_actions(label("HH-005518")))
        self.assertIn("currency: other, ask a person", next_actions(label("KB-2041", currency="other")))

    def test_only_an_invoice_needs_a_po_number(self):
        self.assertEqual(next_actions(label("GS-77")), ["po_number: null, a person adds it"])
        self.assertIn("po_number: null, leave it blank", next_actions(label("MC-2198")))

    def test_a_document_without_a_record_goes_to_a_person_and_the_next_one_still_runs(self):
        client, out = ScriptedClient([reply("end_turn", text("A pro forma."))] * MAX_TRIES + SCRIPT[1:]), StringIO()
        with patch("claude_env.get_client", return_value=client), redirect_stdout(out):
            main()
        # The lines with # are step 4's note (explain.py).
        self.assertRegex(out.getvalue(), rf"\[3\] {DOCS[0]}\n(# .+\n)+\[4\]   to a person: no tool call\n")
        self.assertIn("currency: unclear, ask a person", out.getvalue())


if __name__ == "__main__":
    unittest.main()
