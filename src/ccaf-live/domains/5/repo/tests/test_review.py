"""A confidence counts only after it was measured, per field and kind of form; what has no room waits; the sample watches."""

import json
import random
import unittest

from backend import bank, loan_forms
from claude_env import ScriptedClient, reply, text
from demo.loan_day import SCRIPT
from review.calibration import FEWEST, GOAL, NEWEST, SEGMENTS, Labels, accuracy, doubtful, same, stated
from review.old_rule import old_day
from review.read_form import FIELDS, Value, read_form
from review.review_day import SAMPLE, FormDesk
from review.worklist import ROOM, note

GOOD = {"name": "Maya Lopez", "amount": 5000, "income": 3000, "since": "2015-04"}
INCOME = ("handwritten", "income")


def form(form_id: str, kind: str = "online", confidence: float = 0.97, **other) -> list[Value]:
    """A form as Claude has read it. other: a field that differs, as field=(value, confidence)."""
    return [Value(form_id, kind, name, *other.get(name, (GOOD[name], confidence))) for name in FIELDS]


def labels(*checked: tuple[float, bool], segment=INCOME) -> Labels:
    made = Labels()
    made.checked[segment] = [*checked]
    return made


class ReviewTest(unittest.TestCase):
    def setUp(self):
        bank.reset()
        self.asked = []

    def desk(self, room: int = ROOM, paper=None, **options) -> FormDesk:
        """A desk that has measured everything: 50 right labels in each segment. The paper says GOOD, unless `paper` differs."""
        def person(form_id: str, name: str):
            self.asked.append((form_id, name))
            return (paper or {}).get((form_id, name), GOOD[name])

        desk = FormDesk(ScriptedClient([]), person, room=room, **options)
        desk.labels.checked = {segment: [(0.95, True)] * NEWEST for segment in SEGMENTS}
        return desk


class ReadingTest(ReviewTest):
    def read(self, *replies, form_id="F-1") -> list[Value]:
        return read_form(ScriptedClient([*replies]), loan_forms.Form(form_id, "online", "LOAN FORM"))

    def test_an_answer_that_cannot_be_used_has_no_value_and_no_confidence(self):
        for name, value, confidence in (
                ("name", "", 0.99), ("name", "  ", 0.99), ("name", None, 0.99), ("name", 12, 0.99), ("amount", "5,000", 0.99),
                ("amount", -5, 0.99), ("amount", True, 0.99), ("amount", 0, 0.99), ("income", 3000.5, 0.99), ("since", "04/2015", 0.99),
                ("since", "2015-13", 0.99), ("since", "2099-01", 0.99), ("since", 2015, 0.99), ("income", 3000, None), ("income", 3000, "0.99"),
                ("income", 3000, True), ("income", 3000, 7), ("income", 3000, -1), ("income", 3000, float("nan")), ("income", 3000, [0.9])):
            fields = {n: {"value": GOOD[n], "confidence": 0.9} for n in FIELDS} | {name: {"value": value, "confidence": confidence}}
            got = {v.field: v for v in self.read(reply("end_turn", text(json.dumps(fields))))}
            self.assertEqual((got[name].value, got[name].confidence), (None, 0.0), (name, value, confidence))
            self.assertEqual(sum(v.confidence == 0.9 for v in got.values()), len(FIELDS) - 1)  # the others are not touched
            self.assertEqual(doubtful([*got.values()], {v.segment: 0.0 for v in got.values()}), [got[name]])

    def test_no_answer_sends_the_whole_form_to_a_person(self):
        for answer in (reply("refusal"), reply("max_tokens", text('{"name"')), reply("end_turn"), reply("end_turn", text("[]")),
                       reply("end_turn", text('{"name": null, "amount": 3, "income": [], "since": "x"}'))):
            values = self.read(answer)
            self.assertEqual([v.field for v in values], [*FIELDS])
            self.assertEqual(len(doubtful(values, dict.fromkeys(SEGMENTS, 0.0))), len(FIELDS))

    def test_the_request_holds_the_scanned_text_and_never_the_paper(self):
        client, misread = ScriptedClient(SCRIPT), 0
        for one in loan_forms.one_day():
            if one.kind == "handwritten":
                values = {v.field: v for v in read_form(client, one)}
                income = loan_forms.on_paper(one.form_id, "income")
                if not same(values["income"].value, income):
                    misread += 1
                    self.assertGreater(values["income"].confidence, 0.9)
                    self.assertNotIn(f"{income:,}", str(client.requests[-1]))
        self.assertGreater(misread, 5)


class CalibrationTest(ReviewTest):
    def test_a_good_average_hides_one_field_on_one_kind_of_form(self):
        desk = FormDesk(ScriptedClient(SCRIPT), loan_forms.on_paper)
        desk.learn(loan_forms.labelled())
        shares = {segment: accuracy(desk.labels.newest(segment)) for segment in SEGMENTS}
        self.assertGreater(accuracy(desk.labels.everything()), 0.94)
        self.assertEqual(min(shares, key=shares.get), INCOME)
        self.assertLess(shares[INCOME], 0.65)
        self.assertGreater(stated(desk.labels.newest(INCOME)), 0.9)
        thresholds = desk.labels.thresholds()
        self.assertEqual([segment for segment in SEGMENTS if thresholds[segment] is None], [INCOME])
        self.assertLess(thresholds["online", "name"], thresholds["online", "amount"])  # a name needs less than an amount

    def test_a_threshold_stands_where_the_wrong_values_end(self):
        self.assertEqual(labels(*[(0.6, False)] * 5, *[(0.85, True)] * 10, *[(0.95, True)] * 20).threshold(INCOME), 0.85)

    def test_there_is_none_when_wrong_values_are_as_sure_as_right_ones(self):
        self.assertIsNone(labels(*[(0.95, True), (0.97, False), (0.97, True)] * 16).threshold(INCOME))

    def test_few_labels_prove_nothing(self):
        self.assertIsNone(labels(*[(0.99, True)] * (FEWEST - 1)).threshold(INCOME))
        self.assertIsNone(Labels().threshold(INCOME))
        self.assertEqual(labels(*[(0.99, True)] * FEWEST).threshold(INCOME), 0.99)

    def test_an_average_cannot_hide_a_wrong_value_right_at_the_threshold(self):
        made = labels((0.80, False), *[(0.97, True)] * 49)
        self.assertGreaterEqual(accuracy(made.newest(INCOME)), GOAL)
        self.assertEqual(made.threshold(INCOME), 0.97)

    def test_one_lucky_guess_far_below_the_others_proves_nothing(self):
        self.assertEqual(labels((0.40, True), *[(0.95, True)] * 49).threshold(INCOME), 0.95)

    def test_only_the_newest_labels_count(self):
        made = labels(*[(0.95, True)] * 500, *[(0.95, False)] * 3)
        self.assertIsNone(made.threshold(INCOME))

    def test_a_missing_value_is_no_label(self):
        made = Labels()
        self.assertTrue(made.add(Value("F-1", *INCOME, None, 0.0), None))
        self.assertEqual(made.checked, {})


class RoutingTest(ReviewTest):
    def test_only_the_doubtful_value_goes_to_a_person(self):
        desk = self.desk(pick=lambda items, many: [])
        day = desk.day({"F-1": form("F-1", income=(3000, 0.5)), "F-2": form("F-2")})
        self.assertEqual([(c.form_id, [v.field for v in c.to_check]) for c in day.today], [("F-1", ["income"])])
        self.assertEqual(self.asked, [("F-1", "income")])  # the person gets a form and a field, not what Claude has read

    def test_what_a_person_finds_is_what_goes_on(self):
        day = self.desk(paper={("F-1", "income"): 8000}).day({"F-1": form("F-1", income=(3000, 0.5))})
        self.assertEqual(day.went_on, {"F-1": {**GOOD, "income": 8000}})

    def test_a_new_kind_of_form_goes_to_a_person_until_it_is_measured(self):
        desk = self.desk()
        day = desk.day({f"F-{n}": form(f"F-{n}", "by phone", 1.0) for n in range(FEWEST)})
        self.assertEqual({len(c.to_check) for c in day.today}, {len(FIELDS)})
        self.assertIn("never measured", note(day.today[0]))
        self.assertEqual(desk.day({"F-99": form("F-99", "by phone", 1.0)}).flagged, 0)  # now there are labels enough

    def test_what_the_queue_finds_is_no_label(self):
        """The queue holds only the doubtful values, so its share of wrong ones says nothing about the field."""
        desk = self.desk(pick=lambda items, many: [])
        desk.day({f"F-{n}": form(f"F-{n}", income=(9, 0.5)) for n in range(30)})
        self.assertEqual(desk.labels.newest(("online", "income")), [(0.95, True)] * NEWEST)


class SampleTest(ReviewTest):
    def day_of(self, desk: FormDesk, kind: str = "printed", first: int = 0, many: int = 30, **other) -> object:
        return desk.day({f"F-{n}": form(f"F-{n}", kind, **other) for n in range(first, first + many)})

    def test_every_kind_gives_the_same_number_of_forms(self):
        desk = self.desk()
        mixed = {f"F-{n}": form(f"F-{n}", "online" if n % 20 else "printed") for n in range(200)}
        kinds = [c.values[0].kind for c in desk.day(mixed).today]
        self.assertEqual((kinds.count("online"), kinds.count("printed")), (SAMPLE, SAMPLE))

    def test_two_wrong_values_stop_the_field_before_anything_goes_on(self):
        desk = self.desk(paper={(f"F-{n}", "since"): "2016-04" for n in range(30)})
        day = self.day_of(desk)
        self.assertEqual({values["since"] for values in day.went_on.values()}, {"2016-04"})
        self.assertEqual(len(day.today), 30)
        self.assertEqual(len(self.asked), len({*self.asked}))  # nobody looks up the same value twice
        self.assertEqual(len(desk.labels.newest(("printed", "since"))), 30)  # and each one is one label
        self.assertIsNone(desk.labels.threshold(("printed", "since")))
        self.assertIsNotNone(desk.labels.threshold(("printed", "income")))  # the other fields go on as before
        self.assertIsNotNone(desk.labels.threshold(("online", "since")))

    def test_one_wrong_value_becomes_a_label_and_no_alarm(self):
        desk = self.desk(paper={("F-0", "since"): "2016-04"})
        self.assertEqual(len(self.day_of(desk).today), SAMPLE)
        self.assertEqual(desk.labels.newest(("printed", "since")).count((0.97, False)), 1)
        self.assertEqual(len(desk.labels.newest(("printed", "since"))), NEWEST)

    def test_a_field_opens_again_when_enough_new_labels_are_right(self):
        desk = self.desk(paper={(f"F-{n}", "since"): "2016-04" for n in range(30)})
        self.day_of(desk)
        for day in range(1, 3):  # the paper form is repaired. People still check the field on every form
            self.assertEqual(self.day_of(desk, first=30 * day).flagged, 30)
        self.assertEqual(self.day_of(desk, first=90).flagged, 0)

    def test_random_sample_can_take_the_place_of_evenly(self):
        random.seed(1)
        self.assertEqual(len(self.day_of(self.desk(pick=random.sample)).today), SAMPLE)


class RoomTest(ReviewTest):
    def test_what_has_no_room_waits_and_does_not_go_on(self):
        desk = self.desk(room=10)
        forms = {f"F-{n}": form(f"F-{n}", income=(3000, 0.5)) for n in range(25)}
        day = desk.day(forms)
        self.assertEqual((len(day.today), len(day.waiting)), (10, 15))
        self.assertEqual({*day.went_on} | {c.form_id for c in day.waiting}, {*forms})
        self.assertFalse({*day.went_on} & {c.form_id for c in day.waiting})

    def test_a_form_that_waits_comes_before_todays_forms(self):
        desk = self.desk(room=2, pick=lambda items, many: [])
        desk.day({f"F-{n}": form(f"F-{n}", income=(3000, 0.5)) for n in range(4)})
        day = desk.day({"F-9": form("F-9", confidence=0.1)})
        self.assertEqual([c.form_id for c in day.today], ["F-2", "F-3"])
        self.assertEqual([c.form_id for c in day.waiting], ["F-9"])

    def test_a_form_that_waits_is_measured_with_the_thresholds_of_its_last_day(self):
        desk = self.desk(room=1, pick=lambda items, many: [], paper={("F-1", "since"): "2016-04"})
        desk.day({f"F-{n}": form(f"F-{n}", income=(3000, 0.5)) for n in range(2)})
        desk.labels.checked["online", "since"] = []  # meanwhile nobody trusts this field any more
        self.assertEqual(desk.day({}).went_on["F-1"]["since"], "2016-04")

    def test_the_most_risky_form_comes_first(self):
        desk = self.desk(pick=lambda items, many: [])
        desk.labels.checked["online", "income"] += [(0.5, False)] * 8
        desk.labels.checked["online", "name"] += [(0.5, True)] * 8
        day = desk.day({"F-1": form("F-1", name=("Maya", 0.5)), "F-2": form("F-2", income=(3, 0.5)),
                        "F-3": form("F-3", name=("Maya", 0.5), income=(3, 0.5))})
        self.assertEqual([c.form_id for c in day.today], ["F-3", "F-2", "F-1"])

    def test_the_sample_has_its_place_however_long_the_queue_is(self):
        forms = {f"F-{n}": form(f"F-{n}", confidence=0.97 if n % 5 == 0 else 0.5) for n in range(50)}
        today = self.desk(room=SAMPLE + 2).day(forms).today
        self.assertEqual([c.sampled for c in today], [True] * SAMPLE + [False] * 2)

    def test_without_people_only_sure_values_go_on(self):
        day = self.desk(room=0).day({"F-1": form("F-1", income=(3000, 0.5)), "F-2": form("F-2")})
        self.assertEqual(([*day.went_on], len(day.today), len(day.waiting)), (["F-2"], 0, 1))


class WholeDayTest(ReviewTest):
    def setUp(self):
        super().setUp()
        self.client = ScriptedClient(SCRIPT)
        self.whole = FormDesk(self.client, loan_forms.on_paper)
        self.whole.learn(loan_forms.labelled())
        self.readings = {one.form_id: read_form(self.client, one) for one in loan_forms.one_day()}

    def wrong(self, went_on: dict) -> list[tuple[str, str]]:
        found = []
        for form_id, values in went_on.items():
            for name, value in values.items():
                if not same(value, loan_forms.on_paper(form_id, name)):
                    found.append((form_id, name))
        return found

    def test_the_queue_fits_and_fewer_wrong_values_go_on(self):
        flagged, old = old_day(self.readings, self.whole.labels, loan_forms.on_paper, ROOM)
        day = self.whole.day(self.readings)
        self.assertGreater(flagged, 3 * ROOM)
        self.assertLessEqual(len(day.today), ROOM)
        self.assertEqual((day.waiting, len(day.went_on)), ([], 500))
        self.assertGreater(len(self.wrong(old)), 5 * len(self.wrong(day.went_on)))
        self.assertEqual({name for _, name in self.wrong(day.went_on)}, {"income"})  # 98% is the goal, and two are left

    def test_the_new_paper_form_is_found_on_its_first_day(self):
        self.assertIsNotNone(self.whole.labels.threshold(("handwritten", "since")))
        self.whole.day(self.readings)
        self.assertIsNone(self.whole.labels.threshold(("handwritten", "since")))


if __name__ == "__main__":
    unittest.main()
