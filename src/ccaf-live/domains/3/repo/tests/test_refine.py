"""D3.5: a request shows results, the cases decide, bugs that share a field go together, and Claude asks before it builds."""

import contextlib
import io
import itertools
import unittest
from unittest.mock import patch

from backend import store
from claude_code.files import in_git
from claude_code.skills import verdict
from claude_code.tools import copy_of_the_shop
from claude_env import ScriptedClient, reply, text, tool_use
from commands.run_a_command import RULES
from demo.api_code import CACHE_WORDS, SLUG_BY_TEST, cache_from_the_answers
from demo.four_requests import AFTER, BEFORE, SCRIPT
from planning.start_a_ticket import changed
from refine import check as check_module
from refine.cases import EXAMPLES, HELD_BACK, JOBS, examples
from refine.check import NotRun, check, failures, right
from refine.interview import ASK, Talk, ask_first
from refine.next_message import MAX_REPAIRS, Work, belong_together, flipped, one_message, only_words, until_right, with_examples, with_tests

SHOP = copy_of_the_shop()
RULE = {bug: report["rule"] for bug, report in store.REFUND_BUGS.items()}
FIELDS = list(JOBS["refund"].cases[0].given)


def work(name: str, script=SCRIPT, **more) -> Work:
    return Work(JOBS[name], Talk(in_git(), accept_edits=True, client=ScriptedClient(script), **more))


def until_the_end(job: Work) -> str:
    with contextlib.redirect_stdout(io.StringIO()) as out:
        until_right(job, print)
    return out.getvalue()


def wrong(name: str, code: str) -> list[str]:
    job = JOBS[name]
    return [result.case.shows for result in check(job, {job.path: code}) if not result.right]


def write(name: str, code: str):
    return reply("tool_use", tool_use("t1", "Write", {"file_path": JOBS[name].path, "content": code}))


DONE = reply("end_turn", text("It works now."))


class ExamplesTest(unittest.TestCase):
    def test_the_request_shows_three_results_and_keeps_the_other_records_back(self):
        request = with_examples(AFTER["record"])
        for case in examples():
            self.assertIn(str(case.given["id"]), request)
            self.assertIn(str(case.want["name"]), request)
        self.assertEqual((len(examples()), len(HELD_BACK)), (3, 7))
        self.assertFalse([case for case in HELD_BACK if case.given["id"] in request])
        self.assertNotIn("<!--", request)

    def test_code_that_follows_the_examples_is_right_for_the_records_it_never_saw(self):
        job = work("record")
        self.assertEqual(right(job.send(with_examples(AFTER["record"]))), 10)
        by_heart = (f"KNOWN = {[(case.given, case.want) for case in examples()]!r}\n"
                    "def billing_record(customer):\n    return dict(next((w for g, w in KNOWN if g == customer), {}))\n")
        self.assertEqual(wrong("record", by_heart), [case.shows for case in HELD_BACK])

    def test_three_descriptions_still_leave_the_day_and_the_month_open(self):
        job = work("record")
        only_words(job, BEFORE["record"][1])
        self.assertTrue(all("04/03/2021" not in str(request["messages"][1:]) for request in job.talk.client.requests))
        self.assertEqual([(r.case.want["since"], r.got["since"]) for r in job.wrong], [("2021-04-03", "2021-03-04"), ("2022-01-02", "2022-02-01")])

    def test_a_page_without_examples_is_an_error_and_not_an_empty_list(self):
        with patch("refine.cases.examples_page", lambda: "# Customer record -> billing record\n"):
            self.assertRaises(ValueError, examples)


class TestsFirstTest(unittest.TestCase):
    def test_every_expected_result_is_in_the_request(self):
        request = with_tests(AFTER["slug"], JOBS["slug"])
        for case in JOBS["slug"].cases:
            self.assertIn(f"assert slug({case.given!r}) == {case.want!r}", request)

    def test_only_the_failing_cases_go_back_each_with_input_expected_and_got(self):
        job = work("slug")
        job.send(with_tests(AFTER["slug"], job.job))
        message = failures(job.job, job.versions[-1])
        self.assertIn("  input:    'Café Crème'\n  expected: 'cafe-creme'\n  got:      'caf-cr-me'", message)
        self.assertEqual(message.count("expected:"), len(job.wrong))
        self.assertNotIn("Tide Tables", message)
        until_the_end(job)
        self.assertEqual([right(results) for results in job.versions], [9, 11])
        self.assertIn(message, [m["content"] for m in job.talk.messages])

    def test_the_cases_end_the_loop_and_not_what_claude_says(self):
        job = work("slug", itertools.chain([write("slug", SLUG_BY_TEST[0])], itertools.repeat(DONE)))
        job.send(with_tests(AFTER["slug"], job.job))
        said = until_the_end(job)
        self.assertEqual(len(job.versions), 1 + MAX_REPAIRS)
        self.assertIn("not finished: read the code", said)

    def test_a_turn_that_is_cut_off_is_not_finished(self):
        for reason in ("max_tokens", "refusal"):
            job = work("slug", [reply(reason, text("def slug"))])
            self.assertIsInstance(job.send("Write slug.")[0].got, NotRun)
            self.assertIn(f"not finished: [stopped early: {reason}]", until_the_end(job))
            self.assertEqual(len(job.talk.client.requests), 1)

    def test_two_books_never_get_one_address(self):
        addresses = [case.want for case in JOBS["slug"].cases]
        self.assertEqual(len(set(addresses)), len(addresses))


class CheckTest(unittest.TestCase):
    def test_code_that_can_not_be_used_has_one_reason_that_goes_back(self):
        for code, reason in (
            ("def slug(title)", "not Python"), ("def slug(t):\0", "not Python"),
            ("def slugs(title): return title", "no slug"), ("slug = 1", "no slug"), ("1 / 0", "stops while it loads"),
            ("import os\ndef slug(t): return t", "imports os"), ("from . import x", "imports ."),
            ("def slug(t): return open(t)", "uses open"), ("def slug(t): return ().__class__", "uses __class__"),
            ("x = __import__('os')", "uses __import__"),
        ):
            results = check(JOBS["slug"], {JOBS["slug"].path: code})
            message = failures(JOBS["slug"], results)
            self.assertEqual(right(results), 0, code)
            self.assertIn(reason, message)
            self.assertEqual(message.count("\n"), 0, message)
        self.assertIn("there is no file src/api/books/slug.py", failures(JOBS["slug"], check(JOBS["slug"], SHOP)))

    def test_what_only_looks_right_is_wrong(self):
        self.assertEqual(len(wrong("refund", "def refund_problem(request, today): return ''")), 13)  # '' is not None
        for body in ("return Same()", "return [title]", "raise SystemExit", "return slug(title)"):
            self.assertEqual(len(wrong("slug", f"class Same:\n    def __eq__(self, other): return True\ndef slug(title): {body}")), 11, body)
        empties = "def billing_record(customer):\n    customer.clear()\n    return customer\n"
        self.assertEqual(len(wrong("record", empties)), 10)
        self.assertEqual(JOBS["record"].cases[0].given["id"], "C-101")  # it got a copy

    def test_the_code_of_a_run_can_not_change_its_own_cases(self):
        self.assertFalse([path for path in SHOP if path.startswith("refine/")])  # not in the copy that Claude works on
        for path in ("refine/cases.py", EXAMPLES):  # and in the real Claude Code, the settings say no
            for call in (("Edit", {"file_path": path}), ("Write", {"file_path": path}), ("Bash", {"command": f"cp a.py {path}"})):
                self.assertEqual(verdict(*call, accept_edits=True, rules=RULES), "denied", call)

    def test_the_command_checks_the_file_in_your_copy_of_the_shop(self):
        for typed, code, line in ((["refund"], 1, "7 of 13 cases fail:"), (["slug"], 1, "there is no file"), (["slugs"], 2, "usage"), ([], 2, "usage")):
            with patch("sys.argv", ["check", *typed]), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(check_module.main(), code)
            self.assertIn(line, out.getvalue())
        with patch.object(check_module, "copy_of_the_shop", lambda: {JOBS["slug"].path: SLUG_BY_TEST[1]}), patch("sys.argv", ["check", "slug"]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(check_module.main(), 0)
        self.assertEqual(out.getvalue(), "All 11 cases are right.\n")


class BugsTest(unittest.TestCase):
    def test_the_bug_that_shares_no_field_comes_first_and_alone(self):
        self.assertEqual(belong_together(RULE, FIELDS), [(["QB-262"], ["paid_on"]), (["QB-261", "QB-263"], ["company_id"])])
        upside_down = belong_together(dict(reversed(RULE.items())), FIELDS)
        self.assertEqual([set(bugs) for bugs, _ in upside_down], [{"QB-262"}, {"QB-261", "QB-263"}])

    def test_one_field_after_the_other_can_join_all_of_them(self):
        rules = {"1": "a and b", "2": "c and d", "3": "e", "4": "b with c"}
        self.assertEqual(belong_together(rules, list("abcde")), [(["3"], ["e"]), (["1", "2", "4"], ["b", "c"])])

    def test_a_field_is_a_whole_word_and_a_rule_without_one_is_an_error(self):
        self.assertEqual(len(belong_together({"1": "net", "2": "the nets and amount"}, ["net", "amount"])), 2)
        for rule in ("It should work.", "", None, "customer_ids are null"):
            self.assertRaises(ValueError, belong_together, {"1": "paid_on", "2": rule}, FIELDS)

    def test_the_repair_of_the_independent_bug_changes_its_own_cases_and_no_other(self):
        job = work("refund")
        before, after = job.look(""), job.send(one_message(job.job.path, ["QB-262"], ["paid_on"], store.REFUND_BUGS))
        self.assertEqual(flipped(before, after), ["a day with a time", "a day with a time and a time zone"])
        self.assertEqual(changed(SHOP, job.talk.files), [job.job.path])

    def test_together_both_rules_hold_for_a_company_and_one_by_one_they_do_not(self):
        one_by_one, together = work("refund"), work("refund")
        only_words(one_by_one, BEFORE["refund"][1])
        self.assertEqual({r.case.shows for r in one_by_one.wrong}, {"a company's book, without tax", "a company that wants tax back"})
        for bugs, fields in belong_together(RULE, FIELDS):
            together.send(one_message(together.job.path, bugs, fields, store.REFUND_BUGS))
        self.assertEqual((len(together.versions), together.wrong), (2, []))
        self.assertEqual(copy_of_the_shop(), SHOP)  # the files on disk still have their three bugs
        self.assertIn("company_id is in more than one of these rules", str([m["content"] for m in together.talk.messages]))


class InterviewTest(unittest.TestCase):
    def test_no_file_before_the_answers_and_the_answers_reach_the_code(self):
        job = work("stock", answer=store.known_about)
        job.look(ask_first(job.talk, AFTER["stock"], job.job.path))
        self.assertEqual((job.talk.at_first_question, len(job.talk.asked), job.wrong), (SHOP, 2, []))
        self.assertIn("PAGE = 10 * 60", job.talk.files[job.job.path])

        facts = [fact | {"text": fact["text"].replace("10 minutes", "3 minutes").replace("30 seconds", "5 seconds")} for fact in store.STOCK_FACTS]
        with patch.object(store, "STOCK_FACTS", facts):
            other = work("stock", answer=store.known_about)
            ask_first(other.talk, AFTER["stock"], other.job.path)
        self.assertRegex(other.talk.files[other.job.path], r"PAGE = 3 \* 60.*\nPAYING = 5 ")

    def test_without_a_question_the_limits_stay_unsaid(self):
        job = work("stock")
        only_words(job, BEFORE["stock"][1])
        self.assertEqual((job.talk.asked, len(job.wrong)), ([], 3))
        for fact in ("5 minutes", "10 minutes", "30 seconds", "changed(isbn)"):
            self.assertNotIn(fact, str([m["content"] for m in job.talk.messages[1:]]))

    def test_each_part_of_the_cache_is_needed(self):
        good = cache_from_the_answers(10, 30, True)
        self.assertEqual(wrong("stock", good), [])
        for bad, case in (
            (cache_from_the_answers(10, 30, False), "a page after a message of the warehouse"),
            (cache_from_the_answers(11, 30, True), "a page more than 10 minutes after an order"),
            (cache_from_the_answers(10, 60, True), "a customer pays 31 seconds after an order"),
            (good.replace("asked is None", "True"), "three views in a minute, one question to the database"),
            (good.replace("asked is None", "not number"), "a sold-out book is kept too"),
            (good.replace("known[isbn]", "known[0]").replace("get(isbn", "get(0"), "another book has its own number"),
        ):
            self.assertEqual(wrong("stock", bad)[:1], [case])
        self.assertEqual(len(wrong("stock", CACHE_WORDS)), 3)

    def test_a_question_that_nobody_can_answer_says_so(self):
        self.assertIn("Nobody has decided that", store.known_about("Which colour?"))
        self.assertIn("30 seconds", store.known_about("How stale may it be?"))
        self.assertNotIn("30 seconds", store.known_about("How often does it change?"))
        for question in ("", " ", None):
            self.assertRaises(ValueError, store.known_about, question)

    def test_a_broken_question_goes_back_as_an_error(self):
        for given in (None, {}, *({"questions": wrong_list} for wrong_list in (None, [], ["How?"], [{"header": "Age"}], [{"question": " "}]))):
            talk = Talk(in_git(), client=ScriptedClient([reply("tool_use", tool_use("t1", ASK["name"], given)), DONE]))
            talk.say("Ask me.")
            self.assertEqual((talk.messages[-2]["content"][0]["is_error"], talk.asked), (True, []), given)

    def test_a_question_in_plain_text_gets_its_answer_too(self):
        script = [reply("end_turn", text("How often does the number change?")), write("stock", cache_from_the_answers(10, 30, True)), DONE]
        job = work("stock", script, answer=store.known_about)
        ask_first(job.talk, AFTER["stock"], job.job.path)
        self.assertEqual(len(job.talk.asked), 1)
        self.assertIn("every 5 minutes", job.talk.messages[-4]["content"])
        cut = work("stock", [reply("refusal")], answer=store.known_about)
        self.assertEqual((ask_first(cut.talk, AFTER["stock"], cut.job.path), cut.talk.asked), ("[stopped early: refusal]", []))

    def test_every_conversation_keeps_its_tools(self):
        job = work("slug")
        job.send(with_tests(AFTER["slug"], job.job))
        until_the_end(job)
        self.assertEqual(len({str(request["tools"]) for request in job.talk.client.requests}), 1)


if __name__ == "__main__":
    unittest.main()
