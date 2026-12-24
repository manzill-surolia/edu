"""D5.6: a figure never travels without its source, words and date; no conflict is settled in silence; the report names every gap."""

import json
import unittest
from unittest import mock

from backend import bank, market
from backend.papers import PAPERS, Paper, names_with
from backend.planning import planning_table
from claude_env import ScriptedClient, reply, text
from demo.board_day import QUESTIONS, SCRIPT, set_up
from provenance.board_report import BoardReport
from provenance.compare import PARTS, origins, part_of
from provenance.old_synthesis import old_report
from provenance.read_paper import Finding, read_paper
from provenance.synthesis import problems, report_shape

PAPER = Paper("Test Bulletin", "https://test.example/1", "2026-03-27", "The average savings account pays 13.1% a year in all "
              "banks. We asked 61 banks in February 2026. The Test Bulletin comes out twice a year.")
GOOD = {"claim": "Savings accounts pay 13.1%.", "quote": "The average savings account pays 13.1% a year in all banks.", "method": "61 banks",
        "repeats": None, "measured": "2026-02", "value": 13.1, "question": "savings_rate"}


def finding(number: str = "MF-1", value: float = 3.1, source: str = "A", measured: str = "2026-04", **other) -> Finding:
    made = {"question": "savings_rate", "claim": f"It is {value:g}%.", "quote": f"The rate is {value:g}% a year.", "method": "61 banks", "repeats": "",
            "url": "https://a.example", "published": "2026-04-02", "read_on": "2026-04-24"} | other
    return Finding(number=number, value=value, source=source, measured=measured, **made)


def says(answer) -> object:
    return reply("end_turn", text(json.dumps(answer)))


class ProvenanceTest(unittest.TestCase):
    def setUp(self):
        set_up()

    def read(self, *replies, paper: Paper = PAPER):
        return read_paper(ScriptedClient([*replies]), paper, QUESTIONS)


class ReadingTest(ProvenanceTest):
    def test_the_source_comes_from_the_code(self):
        (found,), why_not = self.read(says({"findings": [GOOD]}))
        self.assertEqual((found.source, found.url, found.published, found.read_on, why_not), (PAPER.name, PAPER.url, PAPER.published, bank.today(), ""))

    def test_what_is_not_in_the_paper_is_not_accepted(self):
        for wrong in ({"quote": "The average savings account pays 13.1%, in all banks."}, {"quote": "13.1% a year"}, {"quote": ""},
                      {"quote": "3.1% a year in all banks.", "value": 3.1, "claim": "It is 13.1%."},  # cut out of the middle of 13.1%
                      {"value": 13}, {"value": 61}, {"claim": "Savings accounts pay 14%."}, {"claim": " "}, {"method": "75 banks"},
                      {"measured": "2026-13"}, {"measured": "February 2026"}, {"measured": "2025-02"}, {"measured": "2026-11"}, {"measured": ""},
                      {"repeats": "Rate Portal Index"}, {"repeats": PAPER.name}):
            answer = says({"findings": [GOOD | wrong]})
            found, why_not = self.read(answer, answer)
            self.assertEqual(found, [], wrong)
            self.assertIn("no usable answer for savings_rate: ", why_not, wrong)

    def test_one_question_has_one_finding_in_a_paper(self):
        twice = says({"findings": [GOOD, GOOD]})
        found, why_not = self.read(twice, twice)
        self.assertEqual(found, [])
        self.assertIn("more than one finding", why_not)

    def test_one_wrong_finding_does_not_cost_the_others(self):
        """A paper that is left out as a whole could take its side of a conflict with it."""
        answer = says({"findings": [GOOD, GOOD | {"question": "loan_cost", "value": 8.1}]})
        found, why_not = self.read(answer, answer)
        self.assertEqual(([f.question for f in found], why_not), (["savings_rate"], "no usable answer for loan_cost: 8.1 is not in the quote"))

    def test_a_problem_goes_back_once_with_its_reason(self):
        client = ScriptedClient([says({"findings": [GOOD | {"value": 13}]}), says({"findings": [GOOD]})])
        self.assertEqual(len(read_paper(client, PAPER, QUESTIONS)[0]), 1)
        self.assertIn("13 is not in the quote", client.requests[1]["messages"][0]["content"])

    def test_nothing_found_is_an_answer_and_no_answer_is_none(self):
        self.assertEqual(self.read(says({"findings": []})), ([], ""))
        for silent in (reply("refusal"), reply("max_tokens", text('{"findings": [')), reply("end_turn")):
            self.assertEqual(self.read(silent, silent), ([], "no usable answer for all questions: there was no complete answer"))

    def test_a_paper_that_names_another_one_in_its_quote_repeats_it_also_when_claude_forgets_it(self):
        daily = next(p for p in PAPERS if p.name == "Fairmont Daily")
        quote = daily.text.partition(". ")[0] + "."
        forgot = {"claim": "It is 3.1%.", "quote": quote, "method": "", "repeats": None, "measured": None, "value": 3.1, "question": "savings_rate"}
        self.assertEqual(self.read(says({"findings": [forgot]}), paper=daily)[0][0].repeats, "Rate Portal Index")

    def test_the_gap_closes_when_the_key_may_read_the_table(self):
        with mock.patch.object(market, "KEY_MAY_READ", {"credit unions"}):
            board = BoardReport(ScriptedClient(SCRIPT), QUESTIONS)
            board.read(PAPERS)
        self.assertEqual((board.not_read, part_of(board.found["credit_unions"])), ({}, "one_source"))
        self.assertEqual(board.found["credit_unions"][0].published, bank.today())  # a table is as old as the day on which it was read


class CompareTest(unittest.TestCase):
    def test_equal_figures_need_two_sources_of_their_own(self):
        self.assertEqual(part_of([]), "coverage_gaps")
        self.assertEqual(part_of([finding()]), "one_source")
        self.assertEqual(part_of([finding(), finding("MF-2", source="B")]), "well_established")
        self.assertEqual(part_of([finding(), finding("MF-2", source="B", repeats="the a")]), "one_source")

    def test_nobody_becomes_a_second_source_by_repeating(self):
        for name, repeats in (("two papers repeat one that we don't have", {"A": "X", "B": "The X"}), ("over two corners", {"A": "", "B": "A", "C": "B"}),
                              ("in a circle", {"A": "B", "B": "A"}), ("a circle and one more", {"A": "B", "B": "A", "C": "A"})):
            findings = [finding(source=source, repeats=other) for source, other in repeats.items()]
            self.assertEqual((len(origins(findings)), part_of(findings)), (1, "one_source"), name)

    def test_the_figure_that_is_repeated_most_does_not_win(self):
        self.assertEqual(part_of([finding(), finding(source="B"), finding(source="C", value=2.4)]), "contested")

    def test_different_figures_from_different_years_are_a_change(self):
        self.assertEqual(part_of([finding(measured="2021-03"), finding(value=5.8, source="B")]), "changed_over_time")

    def test_the_end_of_a_year_does_not_turn_a_conflict_into_a_change(self):
        self.assertEqual(part_of([finding(measured="2025-12"), finding(value=2.4, source="B", measured="2026-01")]), "contested")

    def test_an_old_figure_does_not_hide_a_conflict_of_today(self):
        self.assertEqual(part_of([finding(measured="2021-03"), finding(value=2.4, source="B"), finding(value=2.6, source="C")]), "contested")

    def test_without_a_date_of_the_data_the_date_of_the_paper_counts(self):
        old = finding(value=5.8, source="B", measured="", published="2021-06-15")
        self.assertEqual(part_of([finding(), old]), "changed_over_time")


class SynthesisTest(ProvenanceTest):
    FOUND = {"savings_rate": [finding(), finding("MF-2", 2.4, "B")], "credit_unions": []}
    ASKED = {question: QUESTIONS[question] for question in FOUND}
    CONTESTED = {"text": "It is 3.1% or 2.4%.", "why_they_differ": "Other accounts.", "findings": ["MF-1", "MF-2"], "question": "savings_rate"}
    GAP = {"text": "Not known.", "findings": [], "question": "credit_unions"}

    def draft(self, contested=(CONTESTED,), gaps=(GAP,), **more) -> dict:
        return {part: [] for part in PARTS} | {"contested": [*contested], "coverage_gaps": [*gaps]} | more

    def board(self, *replies) -> BoardReport:
        board = BoardReport(ScriptedClient([*replies]), self.ASKED)
        board.found, board.not_read = self.FOUND, {"Table": "no permission"}
        board.write()
        return board

    def test_a_good_draft_has_no_problem(self):
        self.assertEqual(problems(self.draft(), self.ASKED, self.FOUND), {})

    def test_a_conflict_cannot_be_settled_in_silence(self):
        for wrong in ({"text": "It is about 2.75%."}, {"text": "It is 3.1%."}, {"text": "It is 3.1% or 2.4%, so 2.75% on average."},
                      {"text": "It is 3.1% or 2.4%, 0.7 points apart."}, {"findings": ["MF-1"]}, {"findings": ["MF-1", "MF-2", "MF-9"]}, {"findings": []},
                      {"text": ""}, {"why_they_differ": " "}, {"why_they_differ": "The usual rate is 2.8%."}):
            self.assertEqual([*problems(self.draft([self.CONTESTED | wrong]), self.ASKED, self.FOUND)], ["savings_rate"], wrong)

    def test_the_part_comes_from_the_figures_and_not_from_claude(self):
        for draft in (self.draft([], well_established=[self.CONTESTED]), self.draft([]), self.draft([self.CONTESTED] * 2),
                      self.draft(one_source=[self.CONTESTED])):
            self.assertEqual(problems(draft, self.ASKED, self.FOUND), {"savings_rate": ["it needs one entry, in contested"]})

    def test_a_gap_is_not_filled_with_what_claude_knows(self):
        for gap in ({"text": "Usually about 3%."}, {"findings": ["MF-1"]}):
            self.assertEqual([*problems(self.draft(gaps=[self.GAP | gap]), self.ASKED, self.FOUND)], ["credit_unions"], gap)
        self.assertEqual([*problems(self.draft(gaps=[]), self.ASKED, self.FOUND)], ["credit_unions"])

    def test_the_report_is_complete_whatever_claude_writes(self):
        for answer in (reply("refusal"), reply("end_turn", text("no JSON")), says(self.draft([self.CONTESTED | {"text": "It is 2.75%."}])), says(self.draft([], []))):
            report = "\n".join(self.board(answer, answer).as_text())
            for line in ("3.1% A, 2026-04-02", "2.4% B, 2026-04-02", "CONTESTED", "COVERAGE GAPS", "NOT READ: Table: no permission"):
                self.assertIn(line, report)
            self.assertNotIn("2.75", report)

    def test_one_bad_entry_does_not_cost_the_others(self):
        answer = says(self.draft([self.CONTESTED | {"text": "It is 2.75%."}]))
        self.assertEqual([*self.board(answer, answer).entries], ["credit_unions"])

    def test_a_gap_needs_words_too(self):
        self.assertEqual(problems(self.draft(gaps=[self.GAP | {"text": " "}]), self.ASKED, self.FOUND), {"credit_unions": ["a text is empty"]})

    def test_every_part_is_required(self):
        self.assertEqual(report_shape(QUESTIONS)["required"], [*PARTS])


class WholeRunTest(ProvenanceTest):
    def setUp(self):
        super().setUp()
        self.board = BoardReport(ScriptedClient(SCRIPT), QUESTIONS)
        self.board.read(PAPERS)
        self.board.write()

    def test_each_question_stands_in_its_part(self):
        self.assertEqual({question: part_of(findings) for question, findings in self.board.found.items()},
                         {"savings_rate": "contested", "loan_cost": "well_established", "phone_share": "changed_over_time", "credit_unions": "coverage_gaps"})
        self.assertEqual({*self.board.entries}, {*QUESTIONS})
        self.assertIn("may not read the table credit unions", self.board.as_text()[-1])

    def test_every_figure_can_be_looked_up(self):
        papers = {paper.name: paper for paper in PAPERS}
        self.assertEqual(len(self.board.as_data()), 7)
        for row in self.board.as_data():
            paper = papers[row["source"]]
            self.assertIn(row["quote"], paper.text)
            self.assertEqual((row["url"], row["published"]), (paper.url, paper.published))
            self.assertIn(paper.name, names_with(row["value"]))

    def test_the_same_table_sees_a_false_conflict_only_without_dates(self):
        old = old_report(ScriptedClient(SCRIPT), PAPERS, QUESTIONS, lambda line: None)
        self.assertEqual([line for line in planning_table(old["figures"]) if "CONFLICT" in line], ["phone_share: no date 31% and 58% = CONFLICT"])
        self.assertEqual([line for line in planning_table(self.board.as_data()) if "CONFLICT" in line], ["savings_rate: 2026 3.1% and 2.4% = CONFLICT"])

    def test_the_table_takes_the_date_of_the_data_before_the_date_of_the_paper(self):
        row = {"question": "loan_cost", "value": 8.1, "measured": "2025-11", "published": "2026-01-10"}
        self.assertEqual(planning_table([row]), ["loan_cost: 2025 8.1%"])
        self.assertEqual(planning_table([row | {"measured": ""}]), ["loan_cost: 2026 8.1%"])

    def test_the_old_report_has_a_figure_that_nobody_measured(self):
        old = old_report(ScriptedClient(SCRIPT), PAPERS, QUESTIONS, lambda line: None)
        self.assertEqual([f["value"] for f in old["figures"] if not names_with(f["value"])], [2.9])


if __name__ == "__main__":
    unittest.main()
