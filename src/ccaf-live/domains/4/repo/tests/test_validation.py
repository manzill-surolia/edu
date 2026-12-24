"""A record is checked against its document, the exact error goes back once, and only when a second look can help."""

import unittest

from backend import store
from backend.invoices import INVOICES, SHARES, pages_of, text_of
from claude_env import ScriptedClient, reply, text, tool_use
from demo.check_day import SCRIPT, paper
from demo.record_day import READ
from examples.example_desk import wrong_fields
from extraction.record_desk import for_pay_list
from extraction.request import ASK_AGAIN, tool_request
from extraction.tools import misfits
from validation import old_desk
from validation.check_desk import BY_PAGE, TODAY, file_checked, log_findings, post_by_page, read_post
from validation.checks import amounts_in, check, days_in, unprinted
from validation.dismissals import PATTERNS, dismissed_by_pattern, fix_first, review_queue, with_detected_pattern
from validation.passes import by_words, check_credits, file_by_page, read_by_page, shares
from validation.retry import Checked, checked_record
from validation.tools import CREDITS, DELIVERIES, PAPER

LC = text_of("LC-310")
RIGHT = read_post(ScriptedClient(SCRIPT))  # every record of today, as it is after the check


def call(record, name=PAPER["name"], block="t1"):
    return reply("tool_use", tool_use(block, name, record))


def asked(document, *replies):
    """One document with these replies of Claude. Returns (what the loop gives back, the requests)."""
    client = ScriptedClient(list(replies))
    body = document if isinstance(document, str) else document[0]
    return checked_record(client, tool_request(body, [PAPER]), lambda record: check(record, text_of(body))), client.requests


def patterns(record, words):
    return [(f.pattern, f.field) for f in check(record, words)]


class BlindRetryTest(unittest.TestCase):
    def test_the_same_question_again_repairs_nothing(self):
        client = ScriptedClient(SCRIPT)
        read = old_desk.read_post(client, TODAY)
        self.assertEqual([tries for _, _, tries in read.values()], [1, 3, 3, 3, 3])
        self.assertEqual([h["what"] for h in store.HANDOVERS], ["BF-61", "NL-0912", "LC-310"])
        for request in client.requests:
            self.assertEqual(len(request["messages"]), 1)  # no failed record in it
            self.assertNotIn("2026-04-03", request["messages"][0]["content"])  # and no error

    def test_pressed_for_a_value_a_made_up_one_passes(self):
        record, why, _ = old_desk.read_blind(ScriptedClient(SCRIPT), "HP-4417-mail")
        self.assertEqual((why, old_desk.made_up("HP-4417-mail", record)), ("", ["750.00", "500.00"]))
        self.assertEqual(patterns(record, text_of("HP-4417-mail")), [("not_printed", "lines")] * 2)  # the new check sees them


class CheckTest(unittest.TestCase):
    def test_a_right_record_has_no_findings(self):
        for document in ("HP-4417-pdf", "HP-4417-mail", "BF-61", "NL-0912"):
            self.assertEqual(check(RIGHT[document].record, text_of(document)), [], document)
        self.assertEqual(check(paper(READ["Quick Courier"]), text_of("QC-77")), [])  # a deposit is no error
        self.assertEqual(check(paper(READ["STATEMENT OF ACCOUNT"], kind="other"), text_of("HP-ST-03")), [])

    def test_the_same_empty_field_has_two_answers(self):
        mail, flowers = RIGHT["HP-4417-mail"], RIGHT["BF-61"]
        self.assertEqual((mail.first["lines"], flowers.first["lines"]), ([], []))
        self.assertEqual((mail.found, mail.asked), ([], 1))
        self.assertEqual((flowers.found[0].pattern, flowers.asked), ("overlooked", 2))
        self.assertIn("85.00, 36.00, 12.00", flowers.found[0].says)
        self.assertIsNone(flowers.record["lines"][0]["quantity"])  # the mail has none, and nobody asks for it

    def test_a_missing_value_is_looked_up_in_the_document(self):
        pdf = RIGHT["HP-4417-pdf"].record
        for field, words in (("po_number", "PO number: FF-203"), ("due_date", "Payment due: 2026-04-12")):
            for gap in (None, " "):
                (found,) = check(pdf | {field: gap}, text_of("HP-4417-pdf"))
                self.assertEqual((found.pattern, found.field), ("overlooked", field))
                self.assertIn(words, found.says)
        self.assertEqual(patterns(pdf | {"invoice_number": None}, text_of("HP-4417-pdf")), [("overlooked", "invoice_number")])
        self.assertNotIn("due_date", [f.field for f in check(paper(READ["LANTERN CLEANING"]), LC)])  # "TOTAL DUE $421.00" is no day

    def test_a_wrong_value_fits_the_schema_and_fails_the_check(self):
        linen, line = RIGHT["NL-0912"].record, RIGHT["NL-0912"].record["lines"][0]
        for wrong, field in (({"invoice_date": "2026-04-03"}, "invoice_date"), ({"lines": [line]}, "stated_total"),
                             ({"already_paid": 930.0}, "stated_total"), ({"stated_total": 348.0}, "stated_total"),
                             ({"lines": [line, line | {"amount": None}]}, "stated_total"), ({"po_number": "PO-912"}, "po_number"),
                             ({"supplier": "Harbor Paper"}, "supplier"), ({"due_date": "2026-02-30"}, "due_date")):
            self.assertEqual(misfits(PAPER["input_schema"], linen | wrong), [], wrong)
            self.assertIn(field, [f.field for f in check(linen | wrong, text_of("NL-0912"))], wrong)
        (found,) = check(linen | {"lines": [line]}, text_of("NL-0912"))
        self.assertIn("Not in the record: 2.90, 348.00", found.says)

    def test_an_error_cannot_be_ended_by_changing_a_value(self):
        lantern = paper(READ["LANTERN CLEANING"])
        lines = lantern["lines"]
        for trick in ({"stated_total": 412.0}, {"lines": lines[:2] + [lines[2] | {"amount": 41.0}]},
                      {"lines": [*lines, lines[2] | {"what": "Rounding", "amount": 9.0}]}):
            self.assertIn("not_printed", [p for p, _ in patterns(lantern | trick, LC)], trick)
        late = RIGHT["NL-0912"].first
        for trick in ({"invoice_date": "2025-04-03"}, {"due_date": "2026-04-18"}, {"due_date": "2026-05-04"}):
            self.assertIn("not_printed", [p for p, _ in patterns(late | trick, text_of("NL-0912"))], trick)
        self.assertEqual(patterns(late | {"due_date": None}, text_of("NL-0912")), [("overlooked", "due_date")])

    def test_what_the_checks_cannot_see(self):
        pdf, linen = RIGHT["HP-4417-pdf"].record, RIGHT["NL-0912"].record
        self.assertEqual(check(pdf | {"invoice_date": "2026-03-11"}, text_of("HP-4417-pdf")), [])  # the day of the delivery
        one_line = linen | {"stated_total": 348.0, "lines": linen["lines"][1:]}
        self.assertEqual(check(one_line, text_of("NL-0912")), [])  # one line, read as the whole invoice: see the README

    def test_amounts_and_dates_are_read_in_every_form(self):
        self.assertEqual(amounts_in("$133, $1,250.00, 1.180,00, 48,50. On 04.03.2026 or 03/04/2026, no. 00-77, 150 x 250"), [133.0, 1250.0, 1180.0, 48.5])
        self.assertEqual(days_in("2026-03-13, March 20, 9 MAR 26, May 2026"), {(3, 13), (3, 20), (3, 9), (3, 26)})
        self.assertEqual(days_in("04.03.2026 and 18.03.2026"), {(4, 3), (3, 4), (3, 18)})


class RetryTest(unittest.TestCase):
    def test_the_conversation_only_grows_and_ends_with_the_error(self):
        client = ScriptedClient(SCRIPT)
        checked_record(client, tool_request("NL-0912", [PAPER]), lambda r: check(r, text_of("NL-0912")))
        one, two = client.requests
        self.assertEqual({**one, "messages": 0}, {**two, "messages": 0})
        self.assertEqual(two["messages"][:1], one["messages"])
        said, result = two["messages"][1], two["messages"][2]["content"][0]
        self.assertEqual((said["role"], said["content"][0].input["invoice_date"]), ("assistant", "2026-04-03"))
        self.assertEqual((result["type"], result["tool_use_id"], result["is_error"]), ("tool_result", said["content"][0].id, True))
        self.assertIn("written 2026-04-03, due 2026-03-18", result["content"])

    def test_words_first_stay_in_the_conversation(self):
        first, right = RIGHT["NL-0912"].first, RIGHT["NL-0912"].record
        got, requests = asked("NL-0912", reply("end_turn", text("An invoice.")), call(first), reply("end_turn", text("Sorry.")), call(right))
        self.assertEqual((got.left, got.asked), ([], 4))
        self.assertEqual(requests[1]["messages"][-1], {"role": "user", "content": ASK_AGAIN})
        for earlier, later in zip(requests, requests[1:]):
            self.assertEqual(later["messages"][:len(earlier["messages"])], earlier["messages"])

    def test_one_retry_then_a_person(self):
        first = RIGHT["NL-0912"].first
        got, requests = asked("NL-0912", *[call(first)] * 5)
        self.assertEqual((len(requests), len(got.left)), (2, 1))
        store.reset()
        file_checked("NL-0912", got)
        self.assertEqual((store.PAY_LIST, len(store.HANDOVERS)), ([], 1))

    def test_nothing_is_asked_when_nothing_can_be_found(self):
        self.assertEqual(len(asked("HP-4417-mail", call(RIGHT["HP-4417-mail"].record))[1]), 1)
        seen = RIGHT["LC-310"].record  # Claude names the conflict in its first answer
        got, requests = asked("LC-310", call(seen))
        self.assertEqual((len(requests), len(got.left)), (1, 1))
        store.reset()
        file_checked("LC-310", got)
        self.assertIn("total $421.00, lines $412.00", store.HANDOVERS[0]["reason"])

    def test_a_retry_that_broke_off_keeps_the_error(self):
        first = RIGHT["NL-0912"].first
        for stop in ("max_tokens", "refusal"):
            got, _ = asked("NL-0912", call(first), reply(stop, tool_use("t2", PAPER["name"], RIGHT["NL-0912"].record)))
            self.assertEqual((got.record, len(got.left), got.asked), (first, 1, 2), stop)


class FilingTest(unittest.TestCase):
    def test_today_ends_as_a_person_would_end_it(self):
        read = read_post(ScriptedClient(SCRIPT))
        self.assertEqual([got.asked for got in read.values()], [1, 1, 2, 2, 2])
        self.assertEqual([r["invoice_number"] for r in store.PAY_LIST], ["HP-4417", "BF-61", "0912"])  # the mail is a copy
        self.assertEqual(wrong_fields({d: for_pay_list(got.record) for d, got in read.items() if d != "LC-310"}), [])
        self.assertEqual(store.HANDOVERS, [{"what": "LC-310", "reason": "total $421.00, lines $412.00"}])

    def test_a_conflict_is_never_settled_by_the_program(self):
        record = RIGHT["LC-310"].record
        self.assertEqual((record["stated_total"], record["conflict_detected"], len(record["conflicting_values"])), (421.0, True, 2))
        two_days = RIGHT["NL-0912"].record | {"conflict_detected": True, "conflicting_values": [
            {"where": "Due", "value": "18.03.2026"}, {"where": "in the mail", "value": "18.04.2026"}]}
        both = "18.03.2026 (Due) or 18.04.2026 (in the mail)"
        for bad, words in ((two_days, both), (two_days | {"conflicting_values": []}, "without its values"),
                           (two_days | {"conflict_detected": False}, both)):  # the values are listed, only the flag is missing
            store.reset()
            file_checked("NL-0912", Checked(bad, bad, [], [], 1))
            self.assertEqual(store.PAY_LIST, [])
            self.assertIn(words, store.HANDOVERS[0]["reason"])
        log_findings("NL-0912", RIGHT["NL-0912"]._replace(record=two_days | {"conflict_detected": False}))
        self.assertFalse(store.CHECKS[0]["repaired"])  # the date is right now, but nothing is settled

    def test_a_changed_total_still_shows_the_person_both_values(self):
        first = paper(READ["LANTERN CLEANING"])
        got, _ = asked("LC-310", call(first), call(first | {"stated_total": 412.0}))
        store.reset()
        log_findings("LC-310", got)
        file_checked("LC-310", got)
        self.assertEqual(store.PAY_LIST, [])
        self.assertIn("412.00 is not in the document. Before the retry: the amounts can't all be right: total $421.00", store.HANDOVERS[0]["reason"])
        self.assertFalse(store.CHECKS[0]["repaired"])

    def test_an_order_number_that_is_not_found_twice_stops_no_payment(self):
        record = RIGHT["HP-4417-pdf"].record | {"po_number": None}
        got, requests = asked("HP-4417-pdf", call(record), call(record))
        store.reset()
        file_checked("HP-4417-pdf", got)
        self.assertEqual((len(requests), len(store.PAY_LIST)), (2, 1))
        made_up = record | {"po_number": "PO-7"}
        got, _ = asked("HP-4417-pdf", call(record), call(made_up))
        store.reset()
        file_checked("HP-4417-pdf", got)
        self.assertEqual((store.PAY_LIST, len(store.HANDOVERS)), ([], 1))  # but a made-up one does

    def test_other_kinds_go_where_task_4_3_sends_them(self):
        paper_4_3 = paper(READ["STATEMENT OF ACCOUNT"], kind="other", kind_detail="statement of account")
        store.reset()
        file_checked("HP-ST-03", asked("HP-ST-03", call(paper_4_3))[0])
        self.assertEqual((store.PAY_LIST, store.HANDOVERS[0]["reason"]), ([], '"statement of account"'))

    def test_no_record_at_all_goes_to_a_person(self):
        read = read_post(ScriptedClient([reply("refusal")] + SCRIPT))
        self.assertNotIn(TODAY[0], read)
        self.assertEqual(store.HANDOVERS[0], {"what": TODAY[0], "reason": "no record: refusal"})


class ByPageTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)
        self.whole = read_by_page(self.client, BY_PAGE)

    def with_links(self, *links):
        """The credits of page 2, with other ids."""
        page = self.whole.pages[1].record
        return page | {"credits": [c | {"for_delivery": link} for c, link in zip(page["credits"], links)]}

    def test_every_credit_gets_to_its_shop(self):
        self.assertEqual([c["for_delivery"] for c in self.whole.credits], ["D2", "D3"])
        self.assertEqual(shares(self.whole), SHARES[BY_PAGE])
        self.assertEqual(sum(SHARES[BY_PAGE].values()), INVOICES[BY_PAGE]["right"]["total"])
        self.assertEqual(by_words(self.whole.credits[0], self.whole.deliveries), ["D1", "D2"])  # words alone don't decide

    def test_page_two_knows_page_one_only_through_the_list(self):
        page1, page2 = self.client.requests[0]["messages"][0]["content"], self.client.requests[1]["messages"][0]["content"]
        self.assertNotIn("Credits", page1)
        self.assertNotIn("17 Foundry Street", page2)
        self.assertIn("D2: 6 desk lamps, for Tide Books, delivered on 2026-03-09, 120.00", page2)
        self.assertEqual("\n\n".join(pages_of("LC-310")), LC)  # a document without page marks is one page

    def test_a_link_to_nothing_goes_back_and_a_missing_one_to_a_person(self):
        second = self.whole.pages[1]
        self.assertEqual([(f.pattern, f.field) for f in second.found], [("no_such_id", "for_delivery")])
        self.assertIn('"March 9" is no id. The ids are D1, D2, D3', second.found[0].says)
        self.assertNotIn("conflict_detected", self.client.requests[2]["messages"][-1]["content"][0]["content"])  # this tool has no such field
        text2, deliveries = pages_of(BY_PAGE)[1], self.whole.deliveries
        self.assertEqual(check_credits(self.with_links(None, "D3"), text2, deliveries), [])  # nothing to look up again
        file_by_page(BY_PAGE, self.whole._replace(credits=self.with_links(None, "D3")["credits"]))
        self.assertEqual((store.PAY_LIST, store.HANDOVERS[0]["reason"][:19]), ([], "for which delivery?"))
        for bad in ("", "d2", "D9"):
            self.assertEqual([f.pattern for f in check_credits(self.with_links(bad, "D3"), text2, deliveries)], ["no_such_id"], bad)

    def test_the_amounts_of_both_pages_have_to_agree(self):
        text2, deliveries, page = pages_of(BY_PAGE)[1], self.whole.deliveries, self.whole.pages[1].record
        less = {i: d for i, d in deliveries.items() if i != "D1"}
        self.assertIn("sum_differs", [f.pattern for f in check_credits(page, text2, less)])
        self.assertIn("overlooked", [f.pattern for f in check_credits(page | {"credits": page["credits"][:1]}, text2, deliveries)])
        small = deliveries | {"D2": deliveries["D2"] | {"amount": 30.0}}
        self.assertIn("the credits for D2 are $40.00, but it cost $30.00", [f.says for f in check_credits(page, text2, small)])
        minus = page | {"credits": [c | {"amount": -c["amount"]} for c in page["credits"]]}
        self.assertEqual(check_credits(minus, text2, deliveries), [])  # -40.00, as the page prints it

    def test_an_invoice_is_filed_once_and_only_when_both_pages_are_right(self):
        store.reset()
        post_by_page(ScriptedClient(SCRIPT))
        self.assertEqual((store.PAY_LIST, store.HANDOVERS), ([INVOICES[BY_PAGE]["right"]], []))
        half = self.whole.pages[0].record | {"deliveries": []}
        client = ScriptedClient([call(half, DELIVERIES["name"])] * 2 + SCRIPT)
        store.reset()
        post_by_page(client)
        self.assertEqual((len(client.requests), store.PAY_LIST, len(store.HANDOVERS)), (2, [], 1))  # page 2 is not asked for

    def test_what_page_one_does_not_say_about_the_invoice_is_never_paid(self):
        right = self.whole.pages[0].record
        for field, value in (("supplier", "Bright Lights"), ("invoice_number", "BL-9999"), ("invoice_date", "2026-01-31")):
            store.reset()
            post_by_page(ScriptedClient([call(right | {field: value}, DELIVERIES["name"])] * 2 + SCRIPT))
            self.assertEqual((store.PAY_LIST, [h["reason"] for h in store.HANDOVERS]), ([], [f"{field}: {value} is not on this page"]))


class LogTest(unittest.TestCase):
    def test_the_log_says_what_a_retry_repaired(self):
        read_post(ScriptedClient(SCRIPT))
        self.assertEqual([(c["document"], c["pattern"], c["repaired"]) for c in store.CHECKS],
                         [("BF-61", "overlooked", True), ("NL-0912", "date_order", True), ("LC-310", "sum_differs", False)])
        store.reset()
        self.assertEqual(store.CHECKS, [])


class ToolsTest(unittest.TestCase):
    def test_the_tools_are_strict_and_every_answer_fits(self):
        for tool in (PAPER, DELIVERIES, CREDITS):
            self.assertIs(tool["strict"], True)
            self.assertEqual(tool["input_schema"]["required"], list(tool["input_schema"]["properties"]))
        for document, got in RIGHT.items():
            self.assertEqual(misfits(PAPER["input_schema"], got.first) + misfits(PAPER["input_schema"], got.record), [], document)
        whole = read_by_page(ScriptedClient(SCRIPT), BY_PAGE)
        for tool, page in zip((DELIVERIES, CREDITS), whole.pages):
            self.assertEqual(misfits(tool["input_schema"], page.first) + misfits(tool["input_schema"], page.record), [])

    def test_a_scan_with_letters_for_digits_is_not_passed_unseen(self):
        self.assertTrue(unprinted(RIGHT["HP-4417-pdf"].record, text_of("HP-4417-scan")))  # so a person sees it


class DismissalTest(unittest.TestCase):
    def setUp(self):
        from criteria import old_desk as old_reviews
        from demo.review_day import SCRIPT as REVIEWS
        self.client = ScriptedClient(REVIEWS)
        self.reviews = review_queue(self.client, old_reviews.PROMPT, old_reviews.CATEGORIES)

    def test_every_finding_names_its_pattern_in_fixed_words(self):
        from criteria.request import findings_schema
        plain = findings_schema(["logic"])
        schema = with_detected_pattern(plain)
        finding = schema["properties"]["findings"]["items"]
        self.assertEqual(finding["properties"]["detected_pattern"]["enum"], PATTERNS)
        self.assertEqual(finding["required"], list(finding["properties"]))
        self.assertEqual(list(finding["properties"])[-1], "level")  # a short field stays last
        self.assertNotIn("detected_pattern", plain["properties"]["findings"]["items"]["properties"])  # a copy was changed
        sent = self.client.requests[0]["output_config"]["format"]["schema"]
        self.assertIn("detected_pattern", sent["properties"]["findings"]["items"]["required"])
        found = [f for findings in self.reviews.values() for f in findings]
        self.assertEqual(len(found), 17)
        self.assertTrue(all(f["detected_pattern"] in PATTERNS for f in found))

    def test_dismissals_are_counted_by_pattern_and_the_worst_comes_first(self):
        counts = dismissed_by_pattern(self.reviews)
        self.assertEqual(counts["naming"], (3, 3))
        self.assertEqual(counts["silent_skip"], (3, 0))  # a real problem every time: no rule may leave it out
        self.assertEqual(sum(d for _, d in counts.values()), 10)
        self.assertEqual(fix_first(counts), "naming")
        undecided = {"PR-61": [{"file": "paydesk/pay_run.py", "line": 99, "category": "style", "detected_pattern": "naming"}]}
        self.assertEqual(dismissed_by_pattern(undecided), {})  # nobody has decided: it is in no count
        self.assertEqual(fix_first({"silent_skip": (3, 0)}), "")


if __name__ == "__main__":
    unittest.main()
