"""D5.3: an error never looks like "nothing found", each category has its own next step, and the report names every gap."""

import unittest

from backend import customers, market
from claude_env import ScriptedClient, reply, text, tool_use
from demo.rate_market import QUESTIONS, SCRIPT, set_up
from errors.coverage import Area, write_report
from errors.error_form import CATEGORIES, after_tool
from errors.market_report import COORDINATOR, MOST_STARTS, MarketReport
from errors.old_report import old_report
from errors.subagents import TRIES, Sources, run_subagent
from tools.bank_tools import read_result

SAVINGS = {"query": "savings account"}
FIELDS = ["category", "is_retryable", "attempted", "attempts", "raw_error", "partial_results", "alternatives"]


def chapter(number: str) -> dict:
    return {"document": "MS-26", "chapter": number}


class ErrorsTest(unittest.TestCase):
    def setUp(self):
        set_up()
        market.reset()  # no trouble, unless a test plans some
        self.waits = []

    def sources(self, area=None, given_up=None) -> Sources:
        return Sources(area or Area("loans", "?"), {} if given_up is None else given_up, wait=self.waits.append)

    def error(self, sources: Sources, name: str, args: dict) -> dict:
        result = sources.call_tool(name, args)
        self.assertTrue(result["isError"], result)
        return read_result(result)


class OneFormTest(ErrorsTest):
    def test_each_source_says_no_in_its_own_way_and_gets_the_same_fields(self):
        for name, args, trouble, category in (
                ("search_rates", SAVINGS, 503, "transient"), ("search_rates", SAVINGS, 429, "transient"),
                ("search_rates", {"query": "savings > 2"}, None, "validation"), ("read_document", chapter("all"), None, "context_exceeded"),
                ("read_document", chapter("9"), None, "validation"), ("read_document", {"document": "MS-99", "chapter": "1"}, None, "validation"),
                ("read_register", {"table": "credit unions"}, None, "permission"), ("read_register", {"table": "taxis"}, None, "validation")):
            market.TROUBLE["portal"] = [trouble] * TRIES if trouble else []
            error = self.error(self.sources(), name, args)
            self.assertEqual(([*error], error["category"]), (FIELDS, category), (name, args))
            self.assertEqual(error["attempted"], {"tool": name, **args})

    def test_the_words_of_the_source_are_not_changed(self):
        area = Area("bonus", "?")
        self.assertEqual(self.error(self.sources(area), "search_rates", {"query": "bonus > $50"})["raw_error"], "HTTP 400, operator > is not supported")
        self.assertEqual([*area.errors], ["search_rates bonus > $50"])

    def test_an_answer_without_data_is_no_error(self):
        result = after_tool("search_rates", SAVINGS, {"http": 200, "hits": []})
        self.assertEqual((result["isError"], read_result(result)), (False, []))

    def test_what_no_reader_knows_is_unknown_and_never_empty(self):
        for name, raw in (("search_rates", {"http": 200, "text": "closed for maintenance"}), ("search_rates", None), ("search_rates", {"http": [503]}),
                          ("read_document", {}), ("read_document", {"text": ""}), ("read_document", []), ("read_register", None),
                          ("read_register", ""), ("read_register", "<html>login</html>"), ("read_register", '<fault code="DISK-2">bad</fault>')):
            result = after_tool(name, {}, raw)
            self.assertTrue(result["isError"], (name, raw))
            self.assertEqual(read_result(result)["category"], "unknown", (name, raw))

    def test_missing_inputs_reach_no_source(self):
        area = Area("loans", "?")
        for name, args in (("search_rates", {}), ("search_rates", {"query": None}), ("read_document", {"document": "MS-26"}),
                           ("read_document", {"document": 26, "chapter": "1"}), ("read_register", {"table": " "}), ("delete_table", {})):
            self.assertTrue(self.sources(area).call_tool(name, args)["isError"], (name, args))
        self.assertEqual((market.CALLS, area.status), ([], "failed"))


class RepairTest(ErrorsTest):
    def test_only_a_transient_error_is_worth_the_same_call_again(self):
        market.TROUBLE["portal"] = [503, 503]
        area = Area("savings", "?")
        self.assertFalse(self.sources(area).call_tool("search_rates", SAVINGS)["isError"])
        self.assertEqual((len(market.CALLS), self.waits), (3, [1, 2]))
        self.assertEqual(area.repaired, ["search_rates savings account: transient, answered at try 3"])  # solved, but not in silence
        for name, args in (("search_rates", {"query": "savings > 2"}), ("read_register", {"table": "credit unions"})):
            market.CALLS.clear()
            self.assertEqual(self.error(self.sources(), name, args)["attempts"], 1)
            self.assertEqual(len(market.CALLS), 1)

    def test_the_wait_a_source_asks_for_is_kept(self):
        market.TROUBLE["portal"] = [429]
        self.sources().call_tool("search_rates", SAVINGS)
        self.assertEqual(self.waits, [30])

    def test_after_the_last_try_nobody_asks_the_same_again(self):
        market.TROUBLE["slow"] = {("MS-26", "4")}
        given_up, one, other = {}, Area("loans", "?"), Area("homes", "?")
        self.assertEqual(self.error(self.sources(one, given_up), "read_document", chapter("4"))["attempts"], TRIES)
        self.assertEqual(self.error(self.sources(other, given_up), "read_document", chapter(" 4 "))["category"], "transient")
        self.assertEqual(len(market.CALLS), TRIES)
        self.assertEqual((one.status, other.status), ("failed", "failed"))  # it is a gap in both

    def test_a_wrong_input_is_repaired_only_by_a_later_answer_of_the_same_tool(self):
        area = Area("bonus", "?")
        sources = self.sources(area)
        sources.call_tool("search_rates", SAVINGS)
        sources.call_tool("search_rates", {"query": "bonus > $50"})
        sources.call_tool("read_register", {"table": "banks"})
        self.assertEqual(area.status, "partial")
        sources.call_tool("search_rates", {"query": "bonus"})
        self.assertEqual((area.status, area.gaps()), ("answered", []))


class LongDocumentTest(ErrorsTest):
    def test_the_error_names_the_chapters_and_one_of_them_takes_the_place_of_the_whole(self):
        area = Area("loans", "?")
        self.assertIn("4 Renovation loans", self.error(self.sources(area), "read_document", chapter("all"))["alternatives"])
        self.assertEqual(market.CALLS, [])  # the size is looked at before the text is sent
        self.sources(area).call_tool("read_document", chapter("2"))
        self.assertEqual((area.status, area.answers), ("answered", {"read_document MS-26 chapter 2": (True, "1 of 6 chapters")}))

    def test_chapter_by_chapter_fills_a_request_as_well(self):
        area = Area("loans", "?")
        sources = self.sources(area)
        results = [sources.call_tool("read_document", chapter(str(n)))["isError"] for n in range(1, 7)]
        self.assertEqual(results, [False, False, False, False, True, True])  # 183,000 of 200,000 tokens are used after chapter 4
        self.assertEqual((area.status, len(area.gaps())), ("partial", 2))
        self.assertFalse(self.sources(area).call_tool("read_document", chapter("5"))["isError"])  # a new subagent has room again
        self.assertEqual(len(area.gaps()), 1)  # and chapter 5 doesn't stand in for chapter 6

    def test_what_was_read_goes_up_with_the_error(self):
        market.TROUBLE["slow"] = {("MS-26", "4")}
        sources = self.sources()
        for number in ("2", "3"):
            sources.call_tool("read_document", chapter(number))
        self.assertEqual(self.error(sources, "read_document", chapter("4"))["partial_results"],
                         ["read_document MS-26 chapter 2", "read_document MS-26 chapter 3"])


class CoordinatorTest(ErrorsTest):
    def report(self, *replies, questions=None) -> MarketReport:
        return MarketReport(ScriptedClient(list(replies) or SCRIPT), questions or QUESTIONS)

    def start(self, report: MarketReport, area="credit_unions", who="register-reader", task="Read it.") -> dict:
        return report.call_tool("start_subagent", {"subagent": who, "area": area, "task": task})

    def test_the_whole_run(self):
        set_up()
        report = self.report()
        sections = {s["area"]: s for s in report.write()}
        self.assertEqual({name: s["status"] for name, s in sections.items()},
                         {"savings": "answered", "bonus": "nothing found", "loans": "partial", "credit_unions": "failed"})
        self.assertIn("chapter 4: no answer within 30 seconds", sections["loans"]["gaps"][0])
        self.assertIn("8.1%", sections["loans"]["text"])
        self.assertEqual((sections["credit_unions"]["text"], sections["bonus"]["gaps"]), ("", []))
        self.assertEqual(sum(len(area.repaired) for area in report.areas.values()), 3)

    def test_the_old_report_says_nothing_found_for_three_searches_without_an_answer(self):
        set_up()
        said = old_report(ScriptedClient(SCRIPT), QUESTIONS, lambda line: None)
        self.assertEqual(said.count("there are no such offers"), 3)

    def test_a_person_gets_one_note_for_a_missing_right(self):
        table = {"table": "credit unions"}
        asks = [reply("tool_use", tool_use("t1", "read_register", table), tool_use("t2", "read_register", table)), reply("end_turn", text("No answer."))]
        report, before = self.report(*asks, *asks), len(customers.HANDOVERS)
        for area in ("credit_unions", "savings"):
            result = read_result(self.start(report, area))
            self.assertEqual(result["errors"][0]["person"], "H-4")
            self.assertIn("a person has it: H-4", report.areas[area].gaps()[0])
        self.assertEqual(len(customers.HANDOVERS), before + 1)
        self.assertEqual(market.CALLS, ["register credit unions"])

    def test_words_without_a_source_are_no_finding(self):
        report = self.report(reply("end_turn", text("Credit unions pay 3% as far as I know.")))
        result = read_result(self.start(report))
        self.assertEqual((result["status"], result["findings"]), ("failed", []))
        self.assertEqual(report.areas["credit_unions"].gaps(), ["no source was asked"])

    def test_a_subagent_that_stops_early_keeps_its_data_and_can_start_again(self):
        report = self.report(reply("tool_use", tool_use("t1", "search_rates", SAVINGS)), reply("max_tokens", text("Hillc")),
                             reply("end_turn", text("I have nothing to add.")),
                             reply("tool_use", tool_use("t1", "search_rates", SAVINGS)), reply("end_turn", text("Hillcrest Bank pays 3.4%.")))
        result = read_result(self.start(report, "savings", "rate-search"))
        self.assertEqual((result["status"], result["errors"][0]["category"]), ("partial", "broken_off"))
        self.assertIn("Hillcrest Bank", result["findings"][0])
        self.assertEqual(read_result(self.start(report, "savings", "rate-search"))["status"], "partial")  # it asked nobody
        self.assertEqual(read_result(self.start(report, "savings", "rate-search"))["status"], "answered")

    def test_an_area_that_was_never_started_is_a_gap_in_the_report(self):
        for stop in (reply("end_turn", text("All done.")), reply("refusal"), reply("max_tokens", text("I"))):
            sections = self.report(stop).write()
            self.assertEqual([(s["status"], s["text"], s["gaps"]) for s in sections], [("failed", "", ["no source was asked"])] * len(QUESTIONS))

    def test_an_area_can_start_only_so_often(self):
        report = self.report(*[reply("end_turn", text("-"))] * MOST_STARTS)
        for _ in range(MOST_STARTS):
            self.start(report)
        self.assertIn("Go on with what there is", self.start(report)["content"][0]["text"])
        self.assertEqual(len(report.client.requests), MOST_STARTS)

    def test_wrong_inputs_of_the_coordinator_start_nobody(self):
        report = self.report(reply("end_turn", text("-")))
        for args in ({}, {"subagent": None, "area": None, "task": None}, {"subagent": "rate-search", "area": "taxis", "task": "x"},
                     {"subagent": ["rate-search"], "area": {}, "task": "x"}, {"subagent": "rate-search", "area": "savings", "task": " "}):
            self.assertTrue(report.call_tool("start_subagent", args)["isError"], args)
        self.assertEqual(report.client.requests, [])

    def test_the_prompt_says_what_to_do_for_every_category(self):
        for name, category in CATEGORIES.items():
            self.assertIn(f"- {name}: {category.for_coordinator}", COORDINATOR)


class ReportTest(ErrorsTest):
    def loans(self) -> Area:
        market.TROUBLE["slow"] = {("MS-26", "4")}
        area = Area("loans", "?")
        calls = [tool_use(f"t{n}", "read_document", chapter(n)) for n in "24"]
        run_subagent(ScriptedClient([reply("tool_use", *calls), reply("end_turn", text("Personal loans: 8.1%."))]), "document-analysis", "Read.", area, {})
        return area

    def test_the_gap_is_there_whatever_claude_writes(self):
        for answer in ('{"loans": "Everything is known about all loans."}', '{"loans": ""}', "no JSON"):
            section = write_report(ScriptedClient([reply("end_turn", text(answer))]), [self.loans()])[0]
            self.assertEqual(section["status"], "partial")
            self.assertIn("chapter 4", section["gaps"][0])
            self.assertTrue(section["text"])  # without a usable text the findings stand there as they came

    def test_claude_is_asked_only_for_areas_with_findings_but_knows_all_gaps(self):
        client = ScriptedClient([reply("end_turn", text('{"loans": "8.1%."}'))])
        write_report(client, [self.loans(), Area("credit_unions", "?")])
        wanted = client.requests[0]["output_config"]["format"]["schema"]["required"]
        self.assertEqual(wanted, ["loans"])
        self.assertIn("no source was asked", client.requests[0]["messages"][0]["content"])

    def test_no_findings_at_all_needs_no_call_to_claude(self):
        client = ScriptedClient([])
        self.assertEqual(write_report(client, [Area("loans", "?")])[0]["status"], "failed")
        self.assertEqual(client.requests, [])


if __name__ == "__main__":
    unittest.main()
