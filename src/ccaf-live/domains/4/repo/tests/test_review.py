"""One question for each instance, a verdict before a comment, and a figure for each kind and field."""

import json
import unittest

from backend import store
from backend.changes import AUTHOR, FILES, diff_of, files_of, numbered
from backend.read_again import SAMPLES, VALUES, VERDICTS, Rows, rows
from claude_env import ScriptedClient, reply, text
from criteria.request import LEVELS, NotReviewed, for_claude, gaps
from demo.pass_day import SCRIPT, scripted_claude
from review import old_desk
from review.instances import ACROSS, CHECK, VERDICTS as VERDICT_SCHEMA, across_request, across_rules, check_request, file_request, two_places
from review.measure import alarms, as_share, limit, limits, share, stopped, to_check, unread
from review.pass_desk import CHANGE, Review, problems, review, same_line
from review.routing import CLOSES, COMMENT, DROPPED, PERSON, by_id, join, route

LIMITS = {"one file": 0.7, "two files": 0.9}


def finding(level="high", line=5, problem="x", other=None, file="paydesk/money.py") -> dict:
    return {"file": file, "line": line, "category": "logic", "problem": problem, "goes_wrong": "y", "level": level, "other_file": other, "other_line": other and 1}


def verdict(says="confirmed", sure=0.95) -> dict:
    return {"id": "F1", "why": "z", "verdict": says, "confidence": sure}


def sent(request: dict) -> str:
    return "\n".join(m["content"] for m in request["messages"])


class PassesTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.client = ScriptedClient(SCRIPT)
        self.done = review(self.client, CHANGE)
        self.files = files_of(CHANGE)

    def test_every_file_has_an_instance_of_its_own(self):
        self.assertEqual(len(self.client.requests), len(self.files) + 2)
        for file, request in zip(self.files, self.client.requests):
            self.assertEqual([f for f in self.files if f"\n{f}\n" in sent(request)], [file])
            self.assertEqual((request["system"], len(request["messages"])), (for_claude(), 1))

    def test_the_pass_across_the_files_gets_the_code_and_nothing_else(self):
        request = self.client.requests[len(self.files)]
        self.assertEqual(request, across_request(CHANGE))  # built from the change alone, so no finding can be in it
        self.assertIn(numbered(CHANGE), sent(request))
        self.assertEqual(len(request["messages"]), 1)
        for line in AUTHOR[CHANGE][1].splitlines():
            self.assertNotIn(line, sent(request))

    def test_the_check_hears_the_claim_but_not_how_bad_or_why(self):
        request = self.client.requests[-1]
        self.assertIn(self.done.findings[0]["problem"], sent(request))
        self.assertNotIn(self.done.findings[0]["goes_wrong"], sent(request))
        self.assertNotIn('"level"', sent(request))

    def test_no_request_offers_a_tool(self):
        self.assertFalse([r for r in self.client.requests if "tools" in r])

    def test_the_passes_find_what_one_pass_and_the_author_miss(self):
        client = ScriptedClient(SCRIPT)
        one, author = old_desk.one_pass(client, CHANGE), old_desk.by_author(client, CHANGE)
        self.assertEqual([len(problems(CHANGE, f)[0]) for f in (one, author, self.done.per_file, self.done.per_file + self.done.across)], [3, 1, 5, 7])
        self.assertEqual(client.requests[1]["messages"][2:], client.requests[0]["messages"])  # only the author's words are new
        self.assertEqual({k: v for k, v in client.requests[0].items() if k != "messages"}, {k: v for k, v in client.requests[1].items() if k != "messages"})

    def test_the_same_line_is_judged_in_the_same_way(self):
        one = old_desk.one_pass(ScriptedClient(SCRIPT), CHANGE)
        self.assertEqual(same_line(CHANGE, one)[0], ("abroad_file.py:8", "transfer_file.py:8"))
        self.assertEqual(same_line(CHANGE, self.done.per_file), [])

    def test_a_problem_between_two_files_counts_at_either_place(self):
        turned = [f | {"file": f["other_file"], "line": f["other_line"], "other_file": f["file"], "other_line": f["line"]} for f in self.done.across]
        self.assertEqual(set(problems(CHANGE, turned)[0]), set(problems(CHANGE, self.done.across)[0]))

    def test_what_goes_out(self):
        posted = store.COMMENTS[CHANGE]
        self.assertEqual((len(self.done.findings), len(posted)), (9, 6))
        self.assertEqual(len({(f["file"], f["line"]) for f in posted}), 6)
        self.assertEqual([h["reason"] for h in store.HANDOVERS], ["quick_pay.py:7, confirmed, but only 0.80 sure"])
        self.assertTrue(self.done.closed)


class UnfinishedTest(unittest.TestCase):
    def setUp(self):
        store.reset()

    def broken(self, *numbers: int):
        """A review in which these requests break off."""
        script = [reply("refusal") if n in numbers else scripted_claude for n in range(12)]
        return review(ScriptedClient(script), CHANGE)

    def test_a_file_without_an_answer_is_not_a_clean_file(self):
        done = self.broken(1)  # approval.py, where nothing was wrong anyway
        self.assertEqual(done.missing, {"paydesk/approval.py": "refusal"})
        self.assertIn({"what": CHANGE, "reason": "no answer for paydesk/approval.py: refusal"}, store.HANDOVERS)
        self.assertTrue(done.closed)

    def test_without_the_check_a_person_takes_every_finding(self):
        done = self.broken(10)
        self.assertEqual({end for end, _ in done.ends.values()}, {PERSON})
        self.assertNotIn(CHANGE, store.COMMENTS)
        self.assertTrue(done.closed)

    def test_when_every_pass_breaks_off_nothing_says_reviewed(self):
        done = self.broken(*range(10))
        self.assertNotIn(CHANGE, store.COMMENTS)  # an empty list would say "nothing to say"
        self.assertEqual((len(done.missing), done.closed), (10, True))

    def test_a_serious_finding_that_waits_for_a_person_keeps_the_merge_closed(self):
        for level, closed in (("high", True), ("medium", False)):
            done = Review(findings=[finding(level) | {"id": "F1"}], ends={"F1": (PERSON, "only 0.40 sure")})
            self.assertEqual(done.closed, closed)

    def test_a_finding_that_waits_for_a_person_is_no_empty_list(self):
        only = finding("medium", file=files_of("PR-66")[0]) | {"other_file": None, "other_line": None}
        answers = [[only], [], [verdict(sure=0.2)]]  # the file, the pass across, the check
        done = review(ScriptedClient([reply("end_turn", text(json.dumps({"findings": found}))) for found in answers]), "PR-66")
        self.assertEqual((done.closed, len(store.HANDOVERS)), (False, 1))
        self.assertNotIn("PR-66", store.COMMENTS)  # nobody may read there that nothing was found

    def test_a_change_without_a_problem_can_be_merged(self):
        client = ScriptedClient(SCRIPT)
        self.assertFalse(review(client, "PR-66").closed)
        self.assertEqual((store.COMMENTS["PR-66"], store.HANDOVERS), ([], []))
        self.assertEqual(len(client.requests), 2)  # one file and the pass across. There is nothing to check

    def test_a_change_or_a_file_that_does_not_exist_is_an_error(self):
        client = ScriptedClient(SCRIPT)
        for wrong in ("PR-99", "", None):
            with self.assertRaises(LookupError):
                review(client, wrong)
        with self.assertRaises(LookupError):
            file_request(CHANGE, "paydesk/bank.py")
        self.assertEqual(client.requests, [])

    def test_an_old_review_that_broke_off_is_no_empty_one(self):
        with self.assertRaises(NotReviewed):
            old_desk.one_pass(ScriptedClient([reply("max_tokens", text('{"findings": []}'))]), CHANGE)


class RoutingTest(unittest.TestCase):
    def test_the_level_decides_where_a_finding_goes(self):
        self.assertEqual([route(finding(level), verdict(), LIMITS)[0] for level in LEVELS], [CLOSES, COMMENT, COMMENT])

    def test_a_low_confidence_hides_nothing(self):
        for says in ("confirmed", "rejected"):
            self.assertEqual(route(finding(), verdict(says, 0.4), LIMITS)[0], PERSON)
        self.assertEqual(route(finding(), verdict("rejected"), LIMITS)[0], DROPPED)

    def test_sure_enough_is_not_the_same_everywhere(self):
        self.assertEqual({kind: limit(counts, 0.95, 20) for kind, counts in VERDICTS.items()}, LIMITS)
        self.assertEqual(route(finding(), verdict(sure=0.8), LIMITS)[0], CLOSES)
        self.assertEqual(route(finding(other="paydesk/refund.py"), verdict(sure=0.8), LIMITS)[0], PERSON)
        self.assertEqual(route(finding(), verdict(sure=1.0), {"one file": None})[0], PERSON)  # never measured well enough

    def test_only_one_clear_verdict_counts(self):
        claims = [{"id": "F1"}, {"id": "F2"}, {"id": "F3"}]
        judged = [verdict("Confirmed"), verdict() | {"id": "F2"}, verdict("rejected") | {"id": "F2"}, verdict() | {"id": "F9"}]
        self.assertEqual({i: v["verdict"] for i, v in by_id(judged, claims).items()}, {"F1": "confirmed"})
        self.assertEqual(route(finding(), None, LIMITS), (PERSON, "no verdict"))

    def test_a_confidence_that_is_none_counts_as_not_sure(self):
        self.assertEqual([as_share(c) for c in (0.8, 1, 95, -0.1, True, None, "0.9", float("nan"))], [0.8, 1.0, 0, 0, 0, 0, 0, 0])

    def test_two_findings_on_one_line_are_one_comment_with_both_texts(self):
        joined = join([finding("medium", problem="a"), finding("high", problem="b"), finding("low", line=9)])
        self.assertEqual([(f["line"], f["level"], f["problem"]) for f in joined], [(5, "high", "a. Also: b"), (9, "low", "x")])

    def test_a_wrong_claim_does_not_take_a_real_one_on_its_line_along(self):
        real, wrong = finding(problem="int() cuts off a cent"), finding(problem="nonsense")

        def claude(**request):
            if "<claims>" in sent(request):
                judged = [verdict("rejected" if c["problem"] == "nonsense" else "confirmed") | {"id": c["id"]}
                          for c in json.loads(sent(request).split("<claims>\n")[1].split("\n</claims>")[0])]
                return reply("end_turn", text(json.dumps({"findings": judged})))
            return reply("end_turn", text(json.dumps({"findings": [wrong, real] if "Review this one file" in sent(request) else []})))

        store.reset()
        review(ScriptedClient([claude] * 3), "PR-66")
        self.assertEqual([f["problem"] for f in store.COMMENTS["PR-66"]], ["int() cuts off a cent"])


class MeasureTest(unittest.TestCase):
    def setUp(self):
        self.rule = limits(VALUES, 0.98)
        self.every = [row for fields in VALUES.values() for counts in fields.values() for row in counts]

    def test_the_average_hides_the_scans(self):
        self.assertEqual(f"{share(self.every):.0%}", "95%")
        self.assertLess(max(share(counts) for counts in VALUES["scan"].values()), 0.6)
        for field in VALUES["scan"]:  # by field alone they are hidden too
            self.assertGreater(share([row for fields in VALUES.values() for row in fields[field]]), 0.93)

    def test_each_kind_and_field_has_its_own_limit(self):
        self.assertEqual({field: self.rule["mail", field] for field in VALUES["mail"]}, {"supplier": 0.9, "number": 0.8, "date": 0.9, "total": 0.7})
        self.assertEqual({self.rule["scan", field] for field in VALUES["scan"]}, {None})
        for (kind, field), sure in self.rule.items():
            if sure is not None:
                self.assertGreaterEqual(share([row for row in VALUES[kind][field] if row.sure >= sure]), 0.98)

    def test_fewer_wrong_values_get_past_than_with_one_limit(self):
        self.assertEqual([unread(VALUES, rule)[1] for rule in (dict.fromkeys(self.rule, 0.8), self.rule)], [102, 37])

    def test_a_few_right_answers_are_no_proof(self):
        self.assertIsNone(limit([Rows(0.9, 10, 10)], 0.98))
        self.assertIsNone(limit([], 0.98))
        self.assertEqual(limit(rows((60, 60), (0, 0), (1, 1), (9, 0)), 0.98), 0.7)

    def test_what_nobody_has_measured_is_checked(self):
        sure = {"supplier": 0.95, "number": 0.95, "date": 0.95, "total": 0.95}
        self.assertEqual(to_check("mail", sure, self.rule), [])
        self.assertEqual(to_check("mail", sure | {"date": None}, self.rule), ["date"])
        self.assertEqual(to_check("mail", {"supplier": 0.95, "number": 0.95, "date": 0.95}, self.rule), ["total"])
        self.assertEqual(to_check("mail", sure | {"tax_id": 0.99}, self.rule), ["tax_id"])
        for kind in ("scan", "fax", None):
            self.assertEqual(to_check(kind, sure, self.rule), list(sure))

    def test_a_jump_in_the_sample_stops_the_field(self):
        self.assertEqual(alarms(SAMPLES), [("mail", "supplier")])
        now = stopped(self.rule, alarms(SAMPLES))
        self.assertEqual(to_check("mail", {"supplier": 1.0, "number": 1.0, "date": 1.0, "total": 1.0}, now), ["supplier"])
        self.assertEqual(self.rule["mail", "supplier"], 0.9)  # the measured rule is still there for later

    def test_one_mistake_is_no_alarm(self):
        self.assertEqual(alarms({("a", "b"): (0, 0, 1), ("a", "c"): (2, 2, 6), ("a", "d"): (2, 2, 7), ("a", "e"): (3,)}), [("a", "d"), ("a", "e")])


class RulesTest(unittest.TestCase):
    def test_no_note_for_people_reaches_claude(self):
        for system in (across_rules(), old_desk.all_rules(), check_request(CHANGE, [])["system"]):
            self.assertNotIn("<!--", system)
            self.assertNotIn("Who reads it", system)

    def test_the_rules_are_complete_and_the_levels_are_the_same(self):
        for rules in (across_rules(), old_desk.all_rules()):
            self.assertEqual(gaps(rules), [])
            self.assertEqual(rules.split("## Level")[1], for_claude().split("## Level")[1])

    def test_no_example_comes_from_a_pull_request(self):
        # Every line of every code block (between ``` marks) of both files, without its comment.
        lines = []
        for path in (ACROSS, CHECK):
            for block in path.read_text(encoding="utf-8").split("```")[1::2]:
                for line in block.splitlines()[1:]:
                    lines.append(line.split("#")[0].strip())
        self.assertGreater(len(examples := [line for line in lines if line]), 8)
        for pr in FILES:
            self.assertFalse([e for e in examples if e in diff_of(pr)], pr)

    def test_the_schemas_keep_the_rules_of_structured_outputs(self):
        for schema, last in ((two_places(["contract"]), "level"), (VERDICT_SCHEMA, "confidence")):
            item = schema["properties"]["findings"]["items"]
            for part in (schema, item):
                self.assertEqual((list(part["properties"]), False), (part["required"], part["additionalProperties"]))
            self.assertEqual(list(item["properties"])[-1], last)  # a short field at the end, so that a list goes on
            self.assertFalse({"minimum", "maximum", "nullable"} & set(json.dumps(schema).replace('"', " ").split()))


if __name__ == "__main__":
    unittest.main()
