"""The shape of a record is always right, a gap stays a gap, a new kind has a place, and code still checks the values."""

import unittest
from copy import deepcopy

from backend import store
from backend.invoices import FIELDS, INVOICES, NOT_TO_PAY, PRINTED, text_of
from claude_env import ScriptedClient, reply, text, tool_use
from demo.record_day import SCRIPT
from examples.request import NoRecord
from extraction.old_desk import CLOSED_TOOL, file_closed, read_by_words
from extraction.record_desk import (TODAY, disagrees, file_document, for_pay_list, head_then_rest, made_up, read_post, then_tool,
                                     with_sum)
from extraction.request import (ASK_AGAIN, NO_FORCING, Recorded, choice_for, metadata_of, metadata_request, read_call, record_of,
                                tool_request)
from extraction.tools import METADATA, RECEIPT, SUPPLIER_PAPER, TOOLS, misfits

INVOICE = {"kind": "invoice", "kind_detail": None, "supplier": "Harbor Paper", "invoice_number": "HP-1", "invoice_date": "2026-03-13",
           "po_number": None, "tax_id": None, "lines": [{"what": "Paper", "quantity": 1, "price": 90.0, "amount": 90.0}],
           "stated_total": 90.0, "already_paid": None}
SLIP = {"merchant": "Corner Hardware", "receipt_number": "5521", "receipt_date": "2026-03-16", "total": 37.45, "paid_with": "VISA"}
PAPER, TILL = SUPPLIER_PAPER["name"], RECEIPT["name"]


def record(document):
    return record_of(ScriptedClient(SCRIPT), document, TOOLS).record


def filed(tool, value):
    """File one record on an empty desk. Returns (pay list, receipts, the reasons why a person gets it)."""
    store.reset()
    file_document("a document", Recorded(tool, value, 1))
    return list(store.PAY_LIST), list(store.RECEIPTS), [h["reason"] for h in store.HANDOVERS]


def every(schema, key):
    """Every value of a key, at any depth of a schema."""
    if isinstance(schema, dict):
        yield from ([schema[key]] if key in schema else [])
        for part in schema.values():
            yield from every(part, key)
    elif isinstance(schema, list):
        for part in schema:
            yield from every(part, key)


class ShapeTest(unittest.TestCase):
    def test_words_alone_give_replies_that_code_cannot_use(self):
        client = ScriptedClient(SCRIPT)
        usable = [d for d in TODAY if not read_by_words(client, d)[1]]
        self.assertEqual(usable, ["HP-4417-pdf", "HP-ST-03"])
        self.assertTrue(all("tools" not in r and "output_config" not in r for r in client.requests))
        whole = '{"supplier": "A", "invoice_number": "1", "invoice_date": "2026-03-01", "total": 5}'
        self.assertEqual(read_by_words(ScriptedClient([reply("max_tokens", text(whole))]), "QC-77"), (None, "max_tokens"))
        for bad in ("null", "[]", "", whole.replace("5}", "true}"), whole.replace(', "total": 5', "")):
            self.assertIsNone(read_by_words(ScriptedClient([reply("end_turn", text(bad))]), "QC-77")[0], bad)

    def test_the_schemas_follow_the_rules_of_a_strict_tool(self):
        for tool in [*TOOLS, CLOSED_TOOL, METADATA]:
            schema = tool["input_schema"]
            self.assertIs(tool["strict"], True)
            objects = [schema, *(f["items"] for f in schema["properties"].values() if "items" in f)]
            for part in objects:
                self.assertIs(part["additionalProperties"], False)
                self.assertEqual(part["required"], list(part["properties"]))  # a gap is a null, never a missing key
            for refused in ("minimum", "maximum", "exclusiveMinimum", "oneOf", "not", "nullable"):  # the API answers these with 400
                self.assertEqual(list(every(schema, refused)), [], refused)
        nullable = sum(isinstance(t, list) for tool in TOOLS for t in every(tool["input_schema"], "type"))
        nullable += sum(1 for tool in TOOLS for _ in every(tool["input_schema"], "anyOf"))
        self.assertLessEqual(nullable, 16)  # the limit of one request on Claude 5.5 and earlier

    def test_every_record_fits_and_a_wrong_shape_does_not(self):
        client = ScriptedClient(SCRIPT)
        schemas = {tool["name"]: tool["input_schema"] for tool in TOOLS}
        for document in TODAY:
            got = record_of(client, document, TOOLS)
            self.assertEqual(misfits(schemas[got.tool], got.record), [], document)
        for bad in ({"stated_total": "$90.00"}, {"kind": "statement"}, {"supplier": 7}, {"note": "?"}, {"lines": None}):
            self.assertEqual(len(misfits(SUPPLIER_PAPER["input_schema"], INVOICE | bad)), 1, bad)
        self.assertEqual(len(misfits(SUPPLIER_PAPER["input_schema"], {k: v for k, v in INVOICE.items() if k != "tax_id"})), 1)


class RoomForTheTruthTest(unittest.TestCase):
    def test_the_closed_schema_refuses_the_true_answer(self):
        for document in TODAY[:3]:
            true = {"kind": "invoice"} | INVOICES[document]["right"] | PRINTED[document]
            gaps = [f for f, value in PRINTED[document].items() if value is None]
            self.assertEqual(len(misfits(CLOSED_TOOL["input_schema"], true)), len(gaps), document)
            self.assertEqual(misfits(SUPPLIER_PAPER["input_schema"], INVOICE | PRINTED[document]), [])

    def test_gaps_stay_null_only_when_the_schema_allows_it(self):
        old = read_post(ScriptedClient(SCRIPT), [CLOSED_TOOL], file_closed)
        gaps = sum(value is None for document in TODAY for value in PRINTED[document].values())
        self.assertEqual((gaps, sum(map(len, made_up(old).values()))), (8, 8))
        self.assertEqual(round(sum(r["total"] for r in store.PAY_LIST), 2), 3018.45)  # a receipt and a statement are paid too
        new = read_post(ScriptedClient(SCRIPT), TOOLS, file_document)
        self.assertEqual(sum(map(len, made_up(new).values())), 0)
        for document in TODAY[:3]:
            self.assertEqual({f: new[document].record[f] for f in PRINTED[document]}, PRINTED[document])

    def test_without_its_place_in_the_schema_a_mistake_is_back(self):
        tools = deepcopy(TOOLS)
        tools[0]["input_schema"]["properties"]["kind"]["enum"].remove("other")
        read_post(ScriptedClient(SCRIPT), tools, file_document)
        self.assertEqual([r["invoice_number"] for r in store.PAY_LIST], ["HP-4417", "77", "ST-03"])  # HP-4417 is paid twice
        tools = deepcopy(TOOLS)
        tools[0]["input_schema"]["properties"]["po_number"] = {"type": "string"}
        found = read_post(ScriptedClient(SCRIPT), tools, file_document)
        self.assertEqual(made_up(found)["LC-310"], {"po_number": "PO-310"})


class ToolChoiceTest(unittest.TestCase):
    def test_the_request_works_on_every_model_and_only_the_message_changes(self):
        bodies = [tool_request(d, TOOLS) for d in TODAY]
        self.assertTrue(all(b["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True} for b in bodies))
        self.assertTrue(all({**b, "messages": 0} == {**bodies[0], "messages": 0} for b in bodies))
        for body in bodies:
            self.assertFalse({"temperature", "top_p", "top_k", "thinking"} & set(body))
        with self.assertRaises(LookupError):
            tool_request("HP-9999", TOOLS)

    def test_words_instead_of_a_call_are_asked_again_once(self):
        client = ScriptedClient(SCRIPT)
        got = record_of(client, "CH-5521", TOOLS)
        self.assertEqual((got.tool, got.asked, len(client.requests)), (TILL, 2, 2))
        self.assertIn(ASK_AGAIN, client.requests[1]["messages"][0]["content"])
        for stop in ("end_turn", "schema_enforcement_failed"):
            client = ScriptedClient([reply(stop, text("An invoice."))] * 3)
            with self.assertRaises(NoRecord):
                record_of(client, "QC-77", TOOLS)
            self.assertEqual(len(client.requests), 2, stop)

    def test_a_reply_that_broke_off_is_no_record(self):
        call = tool_use("t1", PAPER, INVOICE)
        self.assertIs(read_call(reply("tool_use", text("Here:"), call))[0], call)
        for bad in (reply("max_tokens", call), reply("refusal"), reply("schema_enforcement_failed", call), reply("end_turn", call),
                    reply("tool_use"), reply("tool_use", call, call)):
            self.assertIsNone(read_call(bad)[0])
        for stop in ("max_tokens", "refusal"):
            client = ScriptedClient([reply(stop)] + SCRIPT)
            found = read_post(client, TOOLS, file_document)
            self.assertNotIn(TODAY[0], found)
            self.assertEqual(store.HANDOVERS[0], {"what": TODAY[0], "reason": f"no record: {stop}"})
            self.assertEqual(len(client.requests), 6)  # it was not asked again, the receipt was


class FirstStepTest(unittest.TestCase):
    def test_extract_metadata_is_forced_where_the_model_takes_it(self):
        one = {"disable_parallel_tool_use": True}
        self.assertEqual(choice_for("claude-haiku-5-5", [METADATA]), {"type": "tool", "name": "extract_metadata"} | one)
        self.assertEqual(choice_for("claude-opus-5", TOOLS), {"type": "any"} | one)
        for model in (*NO_FORCING, "claude-opus-5-6-20261001"):  # these answer "any" and a named tool with a 400 error
            self.assertEqual(choice_for(model, [METADATA]), {"type": "auto"} | one, model)
        body = metadata_request("QC-77", "claude-haiku-5-5")
        self.assertEqual([t["name"] for t in body["tools"]], ["extract_metadata"])  # offered alone: no other tool can come first
        self.assertNotIn("thinking", body)  # "enabled" would make the forced choice a 400 error

    def test_the_head_decides_the_next_tool(self):
        heads = {d: metadata_of(ScriptedClient(SCRIPT), d) for d in TODAY}
        self.assertTrue(all(misfits(METADATA["input_schema"], head) == [] for head in heads.values()))
        self.assertEqual({d: then_tool(h) for d, h in heads.items()}, {
            "HP-4417-pdf": PAPER, "LC-310": PAPER, "QC-77": PAPER, "CH-5521": TILL, "HP-ST-03": ""})
        with self.assertRaises(RuntimeError):  # the scripted API refuses as the real one does
            ScriptedClient(SCRIPT).messages.create(**metadata_request("QC-77") | {"model": "claude-opus-5-6"})
        client = ScriptedClient(SCRIPT)
        metadata_of(client, "QC-77", "claude-opus-5-6")  # auto, so it works there too
        self.assertEqual(client.requests[0]["tool_choice"]["type"], "auto")
        with self.assertRaises(NoRecord):
            metadata_of(ScriptedClient([reply("tool_use", tool_use("t1", PAPER, INVOICE))]), "QC-77")

    def test_the_rest_is_asked_only_after_the_head_with_its_tool(self):
        for document, tool in {"QC-77": PAPER, "CH-5521": TILL}.items():
            client = ScriptedClient(SCRIPT)
            head, got = head_then_rest(client, document)
            first, *rest = client.requests
            self.assertEqual([t["name"] for t in first["tools"]], ["extract_metadata"])
            self.assertTrue(rest)  # the enrichment comes after the head, never before or without it
            for request in rest:  # the tool picked from the head is the one tool sent next
                self.assertEqual([t["name"] for t in request["tools"]], [then_tool(head)], document)
            self.assertEqual(got.tool, tool)
        client = ScriptedClient(SCRIPT)
        self.assertIsNone(head_then_rest(client, "HP-ST-03")[1])  # "other": a person, no second request
        self.assertEqual(len(client.requests), 1)


class FilingTest(unittest.TestCase):
    def test_only_a_checked_invoice_gets_to_the_pay_list(self):
        read_post(ScriptedClient(SCRIPT), TOOLS, file_document)
        self.assertEqual(store.PAY_LIST, [INVOICES["HP-4417-pdf"]["right"], INVOICES["QC-77"]["right"]])  # 40.00: the deposit is off
        self.assertEqual([r["merchant"] for r in store.RECEIPTS], ["Corner Hardware"])
        self.assertEqual([h["what"] for h in store.HANDOVERS], ["LC-310", "HP-ST-03"])
        self.assertIn(NOT_TO_PAY["HP-ST-03"], store.HANDOVERS[1]["reason"])

    def test_no_other_kind_is_paid(self):
        for kind, detail, reason in (("other", "payment reminder", '"payment reminder"'), ("OTHER", None, '"a kind without a name"'),
                                     ("other", " ", '"a kind without a name"'), ("credit_note", None, "a credit note")):
            self.assertEqual(filed(PAPER, INVOICE | {"kind": kind, "kind_detail": detail}), ([], [], [reason]))
        self.assertEqual(len(filed(PAPER, INVOICE | {"kind": "Invoice"})[0]), 1)  # capitals make no new kind

    def test_a_record_that_fits_can_still_be_wrong(self):
        line = INVOICE["lines"][0]
        for wrong in ({"stated_total": 99.0}, {"lines": []}, {"lines": [line, line]}, {"lines": [line | {"amount": None}]},
                      {"already_paid": 90.0}, {"already_paid": 95.0}, {"already_paid": -10.0}, {"stated_total": None},
                      {"invoice_number": None}, {"invoice_date": "2026-02-30"},
                      {"stated_total": -5.0, "lines": [line | {"amount": -5.0}]}):
            value = INVOICE | wrong
            self.assertEqual(misfits(SUPPLIER_PAPER["input_schema"], value), [], wrong)
            paid, _, reasons = filed(PAPER, value)
            self.assertEqual((paid, len(reasons)), ([], 1), wrong)

    def test_cents_are_compared_as_cents(self):
        lines = [{"what": "x", "quantity": None, "price": None, "amount": amount} for amount in (0.1, 0.2)]
        self.assertEqual(disagrees(with_sum(INVOICE | {"lines": lines, "stated_total": 0.3})), "")
        self.assertIn("lines $0.30", disagrees(with_sum(INVOICE | {"lines": lines, "stated_total": 0.31})))

    def test_both_totals_are_kept_when_they_disagree(self):
        found = with_sum(record("LC-310"))
        self.assertEqual((found["stated_total"], found["calculated_total"]), (421.0, 412.0))
        self.assertEqual(set(for_pay_list(found)), set(FIELDS))

    def test_a_receipt_is_booked_once_and_never_paid(self):
        self.assertEqual(filed(TILL, SLIP), ([], [SLIP], []))
        file_document("the same again", Recorded(TILL, dict(SLIP), 1))
        self.assertEqual(store.RECEIPTS, [SLIP])
        store.book(SLIP | {"receipt_number": None})  # without a number two equal receipts can be two purchases
        store.book(SLIP | {"receipt_number": None})
        self.assertEqual(len(store.RECEIPTS), 3)
        self.assertEqual(filed(TILL, SLIP | {"total": None})[1:], ([], ["a receipt, no total"]))

    def test_the_new_documents_are_what_a_person_says(self):
        self.assertIn("LC-310", text_of("LC-310"))
        self.assertEqual(INVOICES["LC-310"]["right"]["total"], with_sum(record("LC-310"))["calculated_total"])


if __name__ == "__main__":
    unittest.main()
