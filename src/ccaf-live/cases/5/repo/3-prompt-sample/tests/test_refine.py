"""The prompt: which sample, which section for which problem, and no batch before the sample passes."""

import re
import unittest
from datetime import timezone
from decimal import Decimal

from billing.tests import fixtures, test_everyday
from checks.generated import BROKEN, EDGE_CASE
from ci.batch import batch_requests
from claude_env import reply
from demo.stand_in import stand_in
from pull_requests.backlog import FIXES
from refine.loop import refine
from refine.request import request_for
from refine.sample import by_kind, enough, good, pick, try_sample
from refine.standards import BEFORE, FILE, standards
from tests.helpers import JOURNAL, LOGIN, PAYMENTS, PULLS, REFUNDS, REPORTS, SAMPLE, always, answer


class Sample(unittest.TestCase):
    def test_every_area_and_five_clients(self):
        self.assertEqual([pull.area for pull in SAMPLE], list(FIXES))
        self.assertEqual(len({pull.title.split(":")[0] for pull in SAMPLE}), 5)
        self.assertEqual(len({pull.area for pull in PULLS[-5:]}), 1)  # the newest five are of one kind

    def test_small_areas_are_in_it_too(self):
        few = [pull for pull in PULLS if pull.area == "login"] + [REPORTS]
        self.assertEqual({pull.area for pull in pick(few)}, {"login", "reports"})

    def test_four_of_five_is_not_enough(self):
        self.assertTrue(enough({n: [] for n in range(5)}))
        self.assertFalse(enough({n: ["problem"] * (n == 0) for n in range(5)}))
        self.assertFalse(enough({}))


class Refine(unittest.TestCase):
    def test_the_rounds_end_with_the_file_that_the_batch_sends(self):
        done = refine(always(stand_in), SAMPLE)
        self.assertEqual([good(found) for found in done.rounds], [0, 3, 5])
        self.assertEqual(done.sections, ["Fixtures", "Existing tests", "Edge cases", "Examples"])
        self.assertEqual(done.text, standards())

    def test_every_problem_of_the_old_standards_is_in_every_answer(self):
        found = by_kind(try_sample(always(stand_in), SAMPLE, BEFORE))
        self.assertEqual({kind: len(numbers) for kind, numbers in found.items()}, {"own data": 5, "repeat": 5, "edge case": 5})

    def test_a_rule_taken_out_brings_its_problem_back(self):
        without = re.sub(r"^- Time zones.*\n(  .*\n)*", "", standards(), flags=re.M)
        found = by_kind(try_sample(always(stand_in), SAMPLE, without))
        self.assertEqual({kind: list(numbers) for kind, numbers in found.items()}, {EDGE_CASE: [REPORTS.number]})

    def test_it_stops_when_no_section_is_left(self):
        done = refine(always(answer("nothing useful")), SAMPLE)
        self.assertEqual((len(done.rounds), done.text), (1, BEFORE))
        self.assertFalse(enough(done.rounds[-1]))

    def test_an_answer_without_a_whole_file_is_a_problem(self):
        for given in (answer("import unittest", "max_tokens"), reply("refusal"), reply("end_turn"), answer(""), answer(None)):
            self.assertEqual(list(by_kind(try_sample(always(given), SAMPLE, BEFORE))), [BROKEN])

    def test_the_sample_sends_what_the_batch_will_send(self):
        client = always(stand_in)
        try_sample(client, SAMPLE, standards())
        batch = {request["custom_id"]: request["params"] for request in batch_requests(PULLS, standards())}
        self.assertEqual(client.requests, [batch[f"pr-{pull.number}"] for pull in SAMPLE])


class Standards(unittest.TestCase):
    """What .claude/CLAUDE.md says has to be true, or Claude learns something wrong."""

    def test_the_notes_for_people_are_not_sent(self):
        self.assertIn("Loaded by: Claude Code", FILE.read_text(encoding="utf-8"))
        self.assertNotIn("Loaded by: Claude Code", standards())
        self.assertNotIn("<!--", standards())

    def test_it_lists_the_tests_that_exist(self):
        exist = [name for name in dir(test_everyday.Everyday) if name.startswith("test_")]
        self.assertEqual(sorted(re.findall(r"^- `(test_\w+)`", standards(), re.M)), sorted(exist))

    def test_the_fixtures_work_as_written(self):
        calls = re.findall(r"^- `(create_\w+\(.*?\))`", standards(), re.M)
        self.assertEqual(sorted(call.split("(")[0] for call in calls), sorted(name for name in vars(fixtures) if name.startswith("create_")))
        for call in calls:
            name, value = re.fullmatch(r'(\w+)\(\w+="(.*)"\)', call).groups()
            self.assertEqual(eval(call, vars(fixtures)), getattr(fixtures, name)(), f"{value} is not the default")

    def test_the_examples_are_right(self):
        def new(pull, old="", value=""):
            scope = {"__name__": "example"}
            exec(pull.after.replace(old, value) if old else pull.after, scope)
            return scope[pull.function]

        third = (fixtures.create_invoice(amount="20.00"), "0.3333")
        self.assertEqual(new(REFUNDS)(*third), Decimal("6.67"))
        late = fixtures.create_order("2025-03-01T23:30:00+00:00")
        self.assertEqual(new(REPORTS, "hours=-5", "hours=2")([late], "2025-03-02"), [late])
        self.assertEqual(late.created_at.astimezone(timezone.utc).day, 1)
        self.assertEqual(new(JOURNAL)(fixtures.create_invoice(amount="-50.00"))["type"], "refund")
        invoice = fixtures.create_invoice()
        new(PAYMENTS)(invoice, "80.00")
        self.assertRaises(ValueError, new(PAYMENTS), invoice, "80.00")
        user, login = fixtures.create_user(), new(LOGIN, ">= 5", ">= 3")
        self.assertEqual([login(user, "x"), login(user, "x")], [None, None])
        self.assertIsNotNone(login(user, "right-password"))
        login(user, "x")
        self.assertRaises(PermissionError, login, user, "right-password")
        for words in ('`Decimal("6.67")`', "UTC+2", "`2025-03-02`", '`"refund"`', "`ValueError`", "for 3 tries", "`PermissionError`"):
            self.assertIn(words, standards())


if __name__ == "__main__":
    unittest.main()
