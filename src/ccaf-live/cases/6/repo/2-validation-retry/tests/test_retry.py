"""C6.2: the retry holds the report, the failed record and the exact error, and it stops when it can't help."""

import copy
import unittest

from backend import store
from claude_env import ScriptedClient, reply, text
from demo.scripted_reports import AFTER_ERROR, FIRST, ONE_TRY, WITH_RETRY, call
from extraction.pipeline import AGAIN, extract_with_retry, one_try, process
from reports.reader import read_labels, read_reports
from validation.decide import MAX_RETRIES, PERSON, SAVE

REPORTS, LABELS = read_reports(), read_labels()


def run(report_id: str, *replies):
    """One report through the loop. Returns the result and each request as it was when it was sent."""
    sent = []

    def noted(answer):
        def give(**request):
            sent.append(copy.deepcopy(request))
            return answer
        return give

    return process(ScriptedClient([noted(r) for r in replies]), report_id, REPORTS[report_id]), sent


class RetryTest(unittest.TestCase):
    def setUp(self):
        store.reset()

    def test_the_retry_holds_the_report_the_failed_record_and_the_exact_error(self):
        done, sent = run("FR-101", FIRST["FR-101"], AFTER_ERROR["FR-101"])
        document, failed, error = sent[1]["messages"]
        self.assertIn(REPORTS["FR-101"], document["content"])
        self.assertEqual(failed["content"][0].input["netIncome"], 1_500_000)
        result = error["content"][0]
        self.assertEqual((result["type"], result["tool_use_id"], result["is_error"]), ("tool_result", failed["content"][0].id, True))
        self.assertIn("totalRevenue - totalExpenses = 2,000,000, but netIncome is 1,500,000", result["content"])
        self.assertIn("Net Income:                 $2,000,000    $1,500,000", result["content"])
        self.assertEqual((done.route, done.retries), (SAVE, 1))

    def test_the_start_of_the_conversation_never_changes(self):
        wrong = [call(5_000_000, 3_000_000, n, call_id=f"t{n}") for n in (1_500_000, 1_900_000, 1_800_000)]
        _, sent = run("FR-101", *wrong)
        for earlier, later in zip(sent, sent[1:]):
            self.assertEqual((later["system"], later["tools"]), (earlier["system"], earlier["tools"]))
            self.assertEqual(later["messages"][:len(earlier["messages"])], earlier["messages"])

    def test_a_figure_that_is_not_in_the_report_is_never_retried(self):
        for first in (FIRST["FR-103"], call(3_640_000, 2_640_000, 1_000_000)):  # null, and made up
            done, sent = run("FR-103", first)
            self.assertEqual((done.route, done.retries, len(sent)), (PERSON, 0, 1))
        self.assertNotIn("FR-103", store.SAVED)
        self.assertEqual(len(store.WAITING["FR-103"]["problems"]), 2)

    def test_the_same_figures_twice_go_to_a_person(self):
        done, sent = run("FR-104", FIRST["FR-104"], AFTER_ERROR["FR-104"])
        self.assertEqual((done.route, len(sent)), (PERSON, 2))
        self.assertEqual(store.WAITING["FR-104"]["claude_read"]["netIncome"], 1_400_000)  # as printed, not "corrected"

    def test_the_limit_is_two_retries(self):
        wrong = [call(5_000_000, 3_000_000, n) for n in (1_500_000, 1_900_000, 1_800_000, 1_700_000)]
        done, sent = run("FR-101", *wrong)
        self.assertEqual((done.route, len(sent)), (PERSON, 1 + MAX_RETRIES))
        self.assertEqual(done.why, "still wrong after 2 retries")

    def test_with_no_retries_allowed_there_is_one_request(self):
        client = ScriptedClient([FIRST["FR-101"]])
        self.assertEqual(extract_with_retry(client, REPORTS["FR-101"], max_retries=0).route, PERSON)

    def test_claudes_own_doubt_goes_to_a_person_although_the_sum_holds(self):
        for doubt in ({"confidence": "low"}, {"flags": ["The net income line is smudged."]}):
            done, _ = run("FR-101", call(5_000_000, 3_000_000, 2_000_000, **doubt))
            self.assertEqual((done.route, done.retries, store.SAVED), (PERSON, 0, {}), doubt)
        # A flag on a misread record doesn't end the loop: the retry comes first, and it can settle the doubt.
        misread = call(5_000_000, 3_000_000, 1_500_000, flags=["The figures don't add up."])
        self.assertEqual(run("FR-101", misread, AFTER_ERROR["FR-101"])[0].route, SAVE)

    def test_a_record_that_does_not_fit_the_schema_is_retried_with_the_reason(self):
        done, sent = run("FR-101", call("$5,000,000", None, 2_000_000), AFTER_ERROR["FR-101"])
        self.assertIn("totalRevenue: '$5,000,000' is not of type 'number', 'null'", sent[1]["messages"][2]["content"][0]["content"])
        self.assertEqual(done.route, SAVE)


class NoRecordTest(unittest.TestCase):
    def setUp(self):
        store.reset()

    def test_a_reply_without_a_call_is_asked_for_once_more(self):
        for empty in (reply("end_turn"), reply("end_turn", text("Net income is 2,000,000."))):
            done, sent = run("FR-101", FIRST["FR-101"], empty, AFTER_ERROR["FR-101"])
            self.assertEqual(sent[2]["messages"][-1], {"role": "user", "content": AGAIN})
            self.assertEqual((done.route, done.retries), (SAVE, 1))

    def test_a_refusal_on_the_retry_keeps_the_first_record_for_the_person(self):
        for stop in ("refusal", "max_tokens"):
            done, sent = run("FR-101", FIRST["FR-101"], reply(stop))
            self.assertEqual((done.route, len(sent)), (PERSON, 2))
            waiting = store.WAITING["FR-101"]
            self.assertEqual((waiting["claude_read"]["netIncome"], len(waiting["problems"])), (1_500_000, 1))

    def test_a_report_without_any_record_still_reaches_a_person(self):
        run("FR-101", reply("refusal"))
        self.assertEqual((store.WAITING["FR-101"]["why"], store.WAITING["FR-101"]["claude_read"]), ("no record (refusal)", None))


class BeforeAndAfterTest(unittest.TestCase):
    def test_one_try_saves_nothing_and_the_loop_saves_two_reports_as_printed(self):
        store.reset()
        client = ScriptedClient(ONE_TRY)
        self.assertTrue(all("REJECTED" in one_try(client, r, REPORTS[r]) for r in REPORTS))
        self.assertEqual(store.SAVED, {})
        client = ScriptedClient(WITH_RETRY)
        for report_id, report in REPORTS.items():
            process(client, report_id, report)
        self.assertEqual(store.SAVED, {r: LABELS[r] for r in ("FR-101", "FR-102")})
        self.assertEqual(sorted(store.WAITING), ["FR-103", "FR-104"])
        self.assertEqual(len(client.requests), 7)

    def test_a_record_with_a_gap_is_never_saved(self):
        with self.assertRaises(ValueError):
            store.save("FR-103", FIRST["FR-103"].content[0].input)


if __name__ == "__main__":
    unittest.main()
