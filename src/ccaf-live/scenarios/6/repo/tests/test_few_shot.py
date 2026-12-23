"""S6.3: one example per format, none of them a test document, and a score per field."""

import unittest

from claude_env import ScriptedClient
from demo.few_shot_replies import SCRIPT
from documents.reader import INBOX, read_document
from evals.field_scores import TEST_SET, compare, wrong_fields
from evals.labels import label
from extraction.examples import EXAMPLES
from extraction.extract import as_document
from extraction.few_shot import NOTE, with_examples
from schemas.fields import FIELDS
from schemas.tools import CONFIDENT_TOOL, RECORD_TOOL


class FewShotTest(unittest.TestCase):
    def test_every_format_has_an_example_with_a_reason(self):
        self.assertEqual({e["format"] for e in EXAMPLES}, set(TEST_SET.values()))
        for e in EXAMPLES:
            self.assertTrue(e["why"])
            self.assertEqual(list(e["record"]), list(FIELDS))

    def test_the_examples_show_or_explain_every_field_the_tools_require(self):
        self.assertIn(NOTE, with_examples("a receipt"))
        for tool in (RECORD_TOOL, CONFIDENT_TOOL):
            for e in EXAMPLES:
                for name in set(tool["input_schema"]["required"]) - set(e["record"]):
                    self.assertIn(f"leave out {name}", NOTE)

    def test_no_example_is_a_document_from_the_inbox(self):
        inbox = {read_document(path.stem) for path in INBOX.glob("*.txt")}
        self.assertFalse(inbox & {e["document"] for e in EXAMPLES})

    def test_the_score_names_the_wrong_field(self):
        self.assertEqual(wrong_fields(label("HH-005518", currency="USD"), label("HH-005518")), ["currency"])
        self.assertEqual(wrong_fields(label("KB-2041", vendor="KESTREL BEARINGS LTD"), label("KB-2041")), [])

    def test_both_prompts_read_the_same_documents(self):
        client = ScriptedClient(SCRIPT)
        compare(client, {"without": as_document, "with": with_examples})
        sent = [r["messages"][0]["content"] for r in client.requests]
        for plain, helped in zip(sent[:3], sent[3:]):
            self.assertTrue(helped.startswith("<examples>") and helped.endswith(plain))


if __name__ == "__main__":
    unittest.main()
