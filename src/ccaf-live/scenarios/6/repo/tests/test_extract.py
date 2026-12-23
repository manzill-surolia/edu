"""S6.1: a record is only read from a real tool call."""

import json
import unittest

from jsonschema import Draft202012Validator

from claude_env import ScriptedClient, reply, text, tool_use
from demo.extract_replies import typed_call
from evals.labels import LABELS
from extraction.extract import FIRMER, NoRecord, extract
from schemas.tools import BY_TYPE, RECORD_TOOL, to_record

CALL = reply("tool_use", tool_use("t1", "record_receipt", {"vendor": "Corner Cafe", "issue_date": None, "total": 3.6}))


class ExtractTest(unittest.TestCase):
    def test_the_record_is_the_tools_input(self):
        record = extract(ScriptedClient([CALL]), "a receipt", BY_TYPE)
        self.assertEqual((record["doc_type"], record["total"]), ("receipt", 3.6))

    def test_a_text_answer_is_asked_again_with_a_firmer_instruction(self):
        client = ScriptedClient([reply("end_turn", text("Looks like a receipt.")), CALL])
        self.assertEqual(extract(client, "a receipt", BY_TYPE)["vendor"], "Corner Cafe")
        self.assertNotIn(FIRMER, client.requests[0]["messages"][0]["content"])
        self.assertIn(FIRMER, client.requests[1]["messages"][0]["content"])

    def test_a_cut_off_or_refused_reply_is_not_sent_again(self):
        for stop in ("max_tokens", "refusal", "model_context_window_exceeded"):
            client = ScriptedClient([reply(stop), CALL])
            with self.assertRaises(NoRecord):
                extract(client, "a receipt", BY_TYPE)
            self.assertEqual(len(client.requests), 1)

    def test_either_design_gives_the_same_record(self):
        for doc_id, name in (("KB-2041", "record_invoice"), ("HH-005518", "record_receipt")):
            self.assertEqual(to_record(typed_call(name, doc_id)), LABELS[doc_id])

    def test_a_document_that_is_neither_has_its_own_tool_and_the_same_shape(self):
        record = to_record(typed_call("record_other", "BS-440"))
        self.assertEqual((record["doc_type"], record["doc_type_detail"]), ("other", "pro forma invoice"))
        self.assertEqual(list(Draft202012Validator(RECORD_TOOL["input_schema"]).iter_errors(record)), [])

    def test_one_request_has_at_most_16_nullable_fields(self):  # the limit of Claude 5.5 and earlier
        self.assertLessEqual(json.dumps([tool["input_schema"] for tool in BY_TYPE]).count('"null"]'), 16)

    def test_every_tool_is_strict(self):
        for tool in [*BY_TYPE, RECORD_TOOL]:
            schema = tool["input_schema"]
            self.assertTrue(tool["strict"])
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(schema["required"], list(schema["properties"]))


if __name__ == "__main__":
    unittest.main()
