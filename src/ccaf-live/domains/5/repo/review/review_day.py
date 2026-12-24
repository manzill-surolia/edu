"""
D5.5 · Measure what confidence is worth, then the queue fits the day
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - One accuracy for everything can hide a bad field on one kind of
    document. Split it by kind and field before you automate.
  - Claude gives a confidence for each field. Labelled documents show
    what it is worth, and the thresholds come from there.
  - Stratified random sampling of the high-confidence values goes on
    after that. It measures the errors and finds new kinds.
  - People have little time. They get the values with a low confidence
    and the unclear documents, the most risky ones first.

KEY IDEAS
  - The same 0.90 means one thing for a name and another for an income
    in handwriting. So each field on each kind of form is measured.
  - Distractor: "raise the one threshold for all fields". Wrong: values
    that are wrong with 0.97 still pass, and good names queue up.
  - Distractor: "the queue is too long, so check the least sure ones
    and let the rest pass". Wrong: the rest was flagged for a reason.
  - Distractor: "a random sample can take the place of the queue".
    Wrong: it measures errors, it doesn't stop them.

RUN
  python -m review.review_day          scripted replies, no key
  python -m review.review_day --live   real Claude (key in .env)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.loan_forms import Form
from context.case_facts import quiet
from review.calibration import Labels, doubtful
from review.read_form import Value, read_form
from review.worklist import ROOM, Check, shown, worklist

SAMPLE = 4  # forms of each kind that a person checks from top to bottom, whatever the confidence
TOO_MANY = 2  # wrong values of one field in such a sample. If 98% were right, it would happen once in about 430 samples


def evenly(items: list, many: int) -> list:
    """`many` of them, spread evenly, so that every run is the same. A pattern in the order of the forms could hide errors
    from this, so with real forms use random.sample. It takes the same two inputs."""
    return [items[n * len(items) // many] for n in range(many)]


@dataclass
class Day:
    """What became of the forms of one day."""
    flagged: int = 0  # forms with a value for a person, by the thresholds of the morning
    today: list[Check] = field(default_factory=list)
    waiting: list[Check] = field(default_factory=list)
    went_on: dict[str, dict] = field(default_factory=dict)  # form -> field -> value, for the loan system


class FormDesk:
    """Decides day after day what goes on by itself and what a person checks before.
    person(form_id, field) returns what stands on the paper. It isn't told what Claude has read, because whoever has seen an
    answer tends to confirm it."""

    def __init__(self, client, person, log=quiet, pick=evenly, room: int = ROOM):
        self.client, self.person, self.log, self.pick, self.room = client, person, log, pick, room
        self.labels = Labels()
        self.days, self.waiting = 0, []
        self.looked_up: dict[tuple[str, str], object] = {}  # (form, field) -> what the person saw. Nobody looks twice

    def look_up(self, value: Value):
        key = value.form_id, value.field
        if key not in self.looked_up:
            self.looked_up[key] = self.person(*key)
        return self.looked_up[key]

    def learn(self, forms: list[Form]) -> None:
        # Step 3: Compare forms that people have read, the same number of each kind. In one sample of all forms only a few
        # would be handwritten. Then look at each field on each kind of form, and not only at the average.
        for form in forms:
            for value in read_form(self.client, form):
                self.labels.add(value, self.look_up(value))

    def check_sample(self, readings: dict[str, list[Value]], thresholds: dict) -> set[str]:
        """Compare some of the values that would go on by themselves. Returns the forms of the sample."""
        kinds: dict[str, list[str]] = {}
        for form_id, values in readings.items():
            if len(doubtful(values, thresholds)) < len(values):
                kinds.setdefault(values[0].kind, []).append(form_id)
        sampled: list[str] = []
        for form_ids in kinds.values():
            sampled += self.pick(form_ids, min(SAMPLE, len(form_ids), self.room - len(sampled)))
        self.log(f"[6] sample, before anything goes on: {len(sampled)} forms")

        # Step 6: The same number of each kind, and every value on the form. One wrong value can be chance and becomes a
        # label like the others. Two in one field are none: the labels of last month don't describe these forms any more.
        compared: dict[tuple, list[Value]] = {}
        for value in (v for form_id in sampled for v in readings[form_id] if v not in doubtful(readings[form_id], thresholds)):
            compared.setdefault(value.segment, []).append(value)
        for (kind, name), values in compared.items():
            wrong = [v for v in values if not self.labels.add(v, self.look_up(v))]
            for v in wrong:
                self.log(f"    wrong: {v.form_id} {name} {shown(v.value)} ({v.confidence:.2f}), on paper {shown(self.look_up(v))}")
            if len(wrong) >= TOO_MANY:
                self.labels.start_again((kind, name), len(values))
                self.log(f"    {name}, {kind}: {len(wrong)} of {len(values)} wrong, people check all")
        return {*sampled}

    def day(self, readings: dict[str, list[Value]]) -> Day:
        """One day: today's forms and those that wait from the days before."""
        self.days += 1
        came_on = {check.form_id: check.came_on for check in self.waiting}
        readings = {check.form_id: check.values for check in self.waiting} | readings
        thresholds = self.labels.thresholds()
        flagged = sum(bool(doubtful(values, thresholds)) for values in readings.values())
        self.log(f"[5] {flagged} of {len(readings)} forms have a value for a person")

        sampled = self.check_sample(readings, thresholds)
        thresholds = self.labels.thresholds()
        checks = []
        for form_id, values in readings.items():
            unsure = doubtful(values, thresholds)
            if to_check := {v: self.labels.why(v, thresholds) for v in (values if form_id in sampled else unsure)}:
                risk = sum(self.labels.risk(v.segment, thresholds.get(v.segment)) for v in unsure)
                checks.append(Check(values, to_check, risk, came_on.get(form_id, self.days), form_id in sampled))
        today, self.waiting = worklist(checks, self.room)

        wait = {check.form_id for check in self.waiting}
        went_on = {form_id: {v.field: v.value for v in values} for form_id, values in readings.items() if form_id not in wait}
        for value in (v for check in today for v in check.to_check):
            # Where people check every value, each one is a label. A queue holds only the doubtful values of a field, so
            # what they find there would make the field look worse than it is.
            if thresholds.get(value.segment) is None and (value.form_id, value.field) not in self.looked_up:
                self.labels.add(value, self.look_up(value))
            went_on[value.form_id][value.field] = self.look_up(value)
        return Day(flagged, today, self.waiting, went_on)


def main() -> None:
    import random

    from backend import bank, loan_forms
    from claude_env import LIVE, get_client
    from demo.loan_day import LIVE_DAY, LIVE_LABELS, SCRIPT
    from explain import explained
    from review.calibration import GOAL, accuracy, same, stated
    from review.old_rule import old_day
    from review.read_form import FIELDS
    from review.worklist import note

    say = explained({
        1: "The average is good, so one threshold has to do for every field and every kind of form.",
        2: "Each field has its own confidence, so a person can check one value, not the whole form.",
        3: "Forms that people have read, as many of each kind. The split shows what an average hides.",
        4: "From this confidence on, labelled values were right. Where none is safe, people check all.",
        5: "Each value is compared with the threshold of its own field and kind of form.",
        6: "People also check some values that look safe. Only this shows a new kind of error.",
        7: "One list that fits the day: the sample, then the most risky forms. What has no room waits.",
    })

    def table(title: str, cell) -> None:
        say(f"{title:<14}" + "".join(f"{kind:>13}" for kind in loan_forms.DAY))
        for name in FIELDS:
            print(f"    {name:<10}" + "".join(f"{cell((kind, name)):>13}" for kind in loan_forms.DAY))

    def wrong(went_on: dict[str, dict]) -> list[Value]:
        """The wrong values that went on. Only the papers tell, so the bank never sees this list."""
        return [v for form_id, values in went_on.items() for v in readings[form_id]
                if not same(values[v.field], loan_forms.on_paper(form_id, v.field))]

    bank.reset()
    desk = FormDesk(get_client(SCRIPT), loan_forms.on_paper, say, random.sample if LIVE else evenly)
    last_month = loan_forms.labelled(LIVE_LABELS) if LIVE else loan_forms.labelled()
    forms = loan_forms.one_day(LIVE_DAY) if LIVE else loan_forms.one_day()
    print(f"Reedmoor Bank gets {sum(loan_forms.DAY.values())} loan forms a day. Claude reads\nthem, and people have time to check {ROOM}. From today on\nthere is a new paper form.")
    if LIVE:
        print(f"Here: {len(last_month)} labelled forms and {len(forms)} of today, with one call\nfor each. This takes some minutes.")
    desk.learn(last_month)
    readings = {form.form_id: read_form(desk.client, form) for form in forms}
    labels, thresholds = desk.labels, desk.labels.thresholds()

    if not LIVE:
        print("\nBEFORE: one average, one threshold")
        old_flagged, old = old_day(readings, labels, loan_forms.on_paper, ROOM, say)
        confidences = [v.confidence for v in wrong(old)]
        print(f"Wrong: {len(confidences)} wrong values went on. Claude gave them {min(confidences):.2f} to\n{max(confidences):.2f}, so nobody was asked.")

    print("\nAFTER: the same forms, read in the same way" if not LIVE else "")
    example = max((values for values in readings.values() if values[0].kind == "handwritten"),
                  key=lambda values: max(v.confidence for v in values) - min(v.confidence for v in values))
    say(f"[2] {example[0].form_id + ', ' + example[0].kind:<22}confidence   on paper")
    for v in example:
        print(f"    {v.field:<7}{shown(v.value):<18}{v.confidence:>7.2f}   {shown(loan_forms.on_paper(v.form_id, v.field))}")
    unsure = min(example, key=lambda v: v.confidence)
    text = next(form.text for form in forms if form.form_id == unsure.form_id)
    print(f"    least sure about: {text.splitlines()[1 + FIELDS.index(unsure.field)]}")
    table("[3] right", lambda segment: f"{accuracy(labels.newest(segment)):.0%}" if labels.newest(segment) else "no labels")
    for kind, name in sorted(labels.checked, key=lambda segment: accuracy(labels.newest(segment)))[:1]:
        print(f"    {name}, {kind}: right {accuracy(labels.newest((kind, name))):.0%}, but Claude says {stated(labels.newest((kind, name))):.0%}")
    table("[4] threshold", lambda segment: "a person" if thresholds.get(segment) is None else f"{thresholds[segment]:.2f}")

    day = desk.day(readings)
    say(f"[7] today's list: {len(day.today)} forms, room for {ROOM}, {len(day.waiting)} wait")
    for check in [check for check in day.today if not check.sampled][:1]:
        print("    " + note(check).replace("\n", "\n    "))

    if not LIVE:
        print(f"\n500 forms{'before':>23}{'after':>8}")
        for what, before, after in (("to check", old_flagged, len(day.today) + len(day.waiting)), ("checked", min(old_flagged, ROOM), len(day.today)),
                                    ("go on unchecked", max(old_flagged - ROOM, 0), 0), ("wrong values go on", len(wrong(old)), len(wrong(day.went_on)))):
            print(f"  {what:<22}{before:>8}{after:>8}")
    print("Wrong values that still went on:" if wrong(day.went_on) else "No wrong value went on.")
    for v in wrong(day.went_on):
        print(f"  {v.form_id} {v.field} {shown(v.value)} ({v.confidence:.2f}), on paper {shown(loan_forms.on_paper(v.form_id, v.field))}")
    print(f"The goal is {GOAL:.0%}, not 100%. The sample goes on every day.")


if __name__ == "__main__":
    main()
