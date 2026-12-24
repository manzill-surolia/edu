"""The rules say what to report, a weakness is open now, the place decides the level, and misses are counted."""

import json
import tempfile
import unittest
from pathlib import Path

from backend import store
from backend.changes import diff_of, lines_of, numbered
from backend.decisions import DECISIONS
from claude_env import ScriptedClient, reply, text
from criteria import old_desk
from criteria.request import LEVELS, REPORT, RULES, NotReviewed, for_claude, gaps, parts, read_findings
from criteria.review_desk import QUEUE, compare, review, review_all, switch_off
from criteria.score import by_category, score
from demo.review_day import SCRIPT


def finding(line: int, category: str = "logic", file: str = "paydesk/pay_run.py", level: str = "high") -> dict:
    return {"file": file, "line": line, "category": category, "problem": "x", "goes_wrong": "y", "level": level}


class ReviewDeskTest(unittest.TestCase):
    def setUp(self):
        self.before, _ = review_all(ScriptedClient(SCRIPT), old_desk.review)
        self.client = ScriptedClient(SCRIPT)
        self.after, _ = review_all(self.client)

    def test_every_review_gets_the_rules_and_only_their_categories(self):
        self.assertEqual(len(self.client.requests), len(QUEUE))
        for request in self.client.requests:
            self.assertEqual(request["system"], for_claude())
            item = request["output_config"]["format"]["schema"]["properties"]["findings"]["items"]
            self.assertEqual(item["properties"]["category"]["enum"], ["logic", "security", "resource", "error_handling"])
            self.assertEqual(item["required"], list(item["properties"]))
        self.assertNotIn("<!--", for_claude())  # the notes are for people
        self.assertNotIn("Who reads it", for_claude())

    def test_fewer_false_positives_and_no_problem_lost(self):
        old, new = score(self.before), score(self.after)
        self.assertEqual((old.posted, len(old.no_problem), len(old.missed)), (17, 10, 1))
        self.assertEqual((new.posted, len(new.no_problem), len(new.missed)), (9, 1, 0))
        self.assertEqual(store.COMMENTS["PR-66"], [])  # reviewed, and nothing to say

    def test_a_cut_off_on_confidence_loses_problems_and_keeps_noise(self):
        sure = score(old_desk.cut_off(self.before, 0.8))
        self.assertEqual((len(sure.no_problem), len(sure.missed)), (8, 5))

    def test_a_noisy_category_goes_off_and_hides_its_real_problem(self):
        self.assertEqual(switch_off(self.before), ["style", "comments"])  # security: half of it is real, so it stays on
        left = {pr: [f for f in found if f["category"] not in ("style", "comments")] for pr, found in self.before.items()}
        self.assertIn("the note leaves 3 days late", score(left).missed)
        self.assertEqual(switch_off({"PR-61": [finding(6, "style")]}), [])  # one dismissed finding is not enough

    def test_a_weakness_is_reported_and_talk_about_one_is_not(self):
        self.assertEqual([f["line"] for f in self.before["PR-64"]], [6, 7, 8])
        self.assertEqual([f["line"] for f in self.after["PR-64"]], [8])
        self.assertIn("Avoid", lines_of("PR-64")[-1][3])  # so a filter for such words would drop the real one

    def test_the_same_kind_of_line_gets_its_level_from_the_place(self):
        def levels(reviews):
            return [next(f["level"] for f in reviews[pr] if f["category"] == "error_handling") for pr in ("PR-61", "PR-63", "PR-65")]
        self.assertEqual(levels(self.after), ["high", "medium", "low"])
        self.assertEqual(levels(self.before), ["low", "high", "high"])


class ScoreTest(unittest.TestCase):
    def test_a_review_that_says_nothing_misses_everything(self):
        silent = score({pr: [] for pr in QUEUE})
        self.assertEqual((silent.posted, len(silent.no_problem), len(silent.missed)), (0, 0, 8))

    def test_a_line_that_nobody_decided_on_is_neither_right_nor_wrong(self):
        found = score({"PR-61": [finding(14), finding(7, file="paydesk/other.py")], "PR-99": [finding(1)]})
        self.assertEqual((len(found.undecided), len(found.no_problem), len(found.found)), (3, 0, 0))

    def test_the_line_alone_is_not_enough(self):
        found = score({"PR-61": [finding(7, "style"), finding(7)]})  # a remark about the name, and the loop
        self.assertEqual((len(found.no_problem), list(found.found)), (1, ["the last invoice is never paid"]))

    def test_the_same_problem_twice_is_found_once(self):
        found = score({"PR-61": [finding(7), finding(8)]})
        self.assertEqual((found.posted, len(found.found), len(found.missed)), (2, 1, 1))
        self.assertEqual(by_category({"PR-61": [finding(7), finding(8)]}), {"logic": (2, 0)})

    def test_every_decision_points_at_a_line_of_its_change(self):
        names = [d["problem"] for decisions in DECISIONS.values() for d in decisions if d["problem"]]
        self.assertEqual(len(names), len(set(names)))  # score() keeps the problems by name
        for pr, decisions in DECISIONS.items():
            there = {(file, number) for file, number, _, _ in lines_of(pr)}
            for d in decisions:
                self.assertLessEqual({(d["file"], n) for n in d["lines"]}, there, (pr, d))


class UnfinishedTest(unittest.TestCase):
    def test_a_review_that_broke_off_goes_to_a_person(self):
        whole = json.dumps({"findings": []})
        for bad in (reply("max_tokens", text(whole)), reply("refusal"), reply("end_turn"), reply("end_turn", text("Looks good!")),
                    reply("end_turn", text("[]")), reply("end_turn", text('{"findings": null}'))):
            with self.assertRaises(NotReviewed):
                read_findings(bad)
        reviews, handed_over = review_all(ScriptedClient([reply("refusal"), *SCRIPT]))
        self.assertNotIn("PR-61", reviews)  # not an empty list: that would mean "nothing to say"
        self.assertEqual(handed_over, [{"what": "PR-61", "reason": "not reviewed: refusal"}])
        full, _ = review_all(ScriptedClient(SCRIPT))
        self.assertEqual([pr for pr, _, _ in compare(full, reviews)], QUEUE[1:])  # left out of both counts

    def test_an_unknown_pull_request_is_an_error(self):
        for wrong in ("PR-99", "", None):
            with self.assertRaises(LookupError):
                review(ScriptedClient(SCRIPT), wrong)


class RulesTest(unittest.TestCase):
    def test_rules_with_a_gap_stop_the_review(self):
        rules = for_claude()
        self.assertEqual(gaps(rules), [])
        self.assertEqual(list(parts(rules)["Level"]), LEVELS)
        self.assertEqual(gaps(rules.replace("### low", "### small")), ["level low is not defined"])
        self.assertEqual(gaps(rules.replace("### resource\n", "### race_condition\nTwo things at once.\n\n### resource\n")),
                         ["race_condition has no example"])
        with tempfile.TemporaryDirectory() as folder:
            half = Path(folder) / "half.md"
            half.write_text(RULES.read_text(encoding="utf-8").replace("## Leave out", "## Skip"), encoding="utf-8")
            with self.assertRaises(SystemExit):
                for_claude(half)

    def test_no_example_comes_from_a_pull_request(self):
        # Every line of every code block (between ``` marks) of the rules, without its comment.
        examples = set()
        for names in parts(for_claude()).values():
            for body in names.values():
                for block in body.split("```")[1::2]:
                    for line in block.splitlines()[1:]:
                        examples.add(line.split("#")[0].strip())
        examples -= {""}
        self.assertGreater(len(examples), 10)
        for pr in QUEUE:
            self.assertFalse([e for e in examples if e in diff_of(pr)], pr)

    def test_the_change_is_sent_with_the_numbers_of_its_lines(self):
        self.assertIn("   7 +     for n in range(len(dueInvoices) - 1):", numbered("PR-61"))
        self.assertIn("   8 + - Until March", numbered("PR-64"))  # the change starts at line 3 of the file


if __name__ == "__main__":
    unittest.main()
