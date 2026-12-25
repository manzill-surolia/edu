"""Measure what confidence is worth, then make the queue fit the day.

Claude reads loan forms, with a confidence for each field.
  - Forms that people have read measure what a confidence is worth.
  - Doubtful values go to people, as many forms as fit in their day.
  - A sample of the rest is checked, to see if the measure still holds.

Run:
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

# Names for the types below, from the inside out.
# The values read from one form, in a list.
Values = list[Value]

# Each form -> its values: {"F-2758": [value, value, value, value]}
Readings = dict[str, Values]

# The numbers of several forms, in a list: ["F-2758", "F-2875"]
FormIds = list[str]

# Each kind of form -> the numbers of its forms: {"handwritten": ["F-2758"]}
FormsByKind = dict[str, FormIds]

# One segment: a kind of form and a field, ("handwritten", "since").
Segment = tuple[str, str]

# Each segment -> its values: {("handwritten", "since"): [value, value]}
ValuesBySegment = dict[Segment, Values]

# One field of one form: ("F-2758", "since").
FormField = tuple[str, str]

# Each field of a form -> what the person saw on the paper.
LookedUp = dict[FormField, object]


def evenly(items: list, many: int) -> list:
    """`many` of them, spread evenly, so that every run is the same.

    A pattern in the order of the forms could hide errors from this.
    With real forms use random.sample: it takes the same two inputs.
    """
    return [items[n * len(items) // many] for n in range(many)]


@dataclass
class Day:
    """What became of the forms of one day."""
    flagged: int = 0  # forms with a value for a person, by the thresholds of the morning
    today: list[Check] = field(default_factory=list)
    waiting: list[Check] = field(default_factory=list)
    went_on: dict[str, dict] = field(default_factory=dict)  # form -> field -> value, for the loan system


class FormDesk:
    """Decides day after day what goes on by itself and what a person checks.

    person(form_id, field) returns what stands on the paper.
    It isn't told what Claude has read:
    whoever has seen an answer tends to confirm it.
    """

    def __init__(self, client, person, log=quiet, pick=evenly, room: int = ROOM):
        self.client, self.person, self.log, self.pick, self.room = client, person, log, pick, room
        self.labels = Labels()
        self.days, self.waiting = 0, []
        self.looked_up: LookedUp = {}  # (form, field) -> what the person saw. Nobody looks twice

    def look_up(self, value: Value):
        key = value.form_id, value.field
        if key not in self.looked_up:
            self.looked_up[key] = self.person(*key)
        return self.looked_up[key]

    #   Good practice: build your labelled test set with the same number of each kind of document, compared field by field, so a rare kind's errors still show.

    #   Bad practice: labelling a plain random sample of all documents: rare kinds get only a few labels, and their errors disappear in the overall score.

    # learn(): reads forms that people have read too, and keeps the labels.
    #   def learn(...)     makes a function with this name
    #   self               the FormDesk object it works on
    #   forms: list[Form]  input: the labelled forms, the same number
    #                      of each kind (50)
    #   -> None            returns nothing: it adds to self.labels
    def learn(self, forms: list[Form]) -> None:
        # Step 3:

        # We go through every form of the labelled set.
        for form in forms:
            # read_form(self.client, form) gives one Value per field, with the model's confidence.
            for value in read_form(self.client, form):
                # A call inside a call: a person looks, then the label is kept.
                #   self.labels.add(...)  compares the two; a value that was
                #                         read becomes a label: (0.95, True)
                #   self.look_up(value)   what the person saw on the paper
                self.labels.add(value, self.look_up(value))

    # check_sample(): has a person check some values that would go on by themselves.
    #   def check_sample(...)  makes a function with this name
    #   self                   the FormDesk object it works on
    #   readings: Readings     input: each form -> its values, as read
    #   thresholds: dict       input: each segment -> its threshold, or None
    #   -> set[str]            returns the numbers of the sampled forms
    def check_sample(self, readings: Readings, thresholds: dict) -> set[str]:
        # We will group the form numbers by kind of form.
        kinds: FormsByKind = {}

        # We go through every form of the day, with its values.
        #   for form_id, values  takes each pair apart into two names
        #   readings.items()     pairs: a form's number and its values
        for form_id, values in readings.items():
            # A form with a value that would go on by itself joins its kind's list.
            #   doubtful(...)              the values a person must check
            #   len(...) < len(values)     fewer than all the form's values
            #   kinds.setdefault(..., [])  that kind's list; an empty one
            #                              is made if it isn't there yet
            #   values[0].kind             the form's kind, "printed"
            #   .append(form_id)           adds the form's number to it
            if len(doubtful(values, thresholds)) < len(values):
                kinds.setdefault(values[0].kind, []).append(form_id)

        # We start an empty sample.
        sampled: FormIds = []

        # For each kind of form, we add some of its forms to the sample.
        #   kinds.values()  the form numbers, a list for each kind
        for form_ids in kinds.values():
            # We count the forms on this kind's list with len().
            on_list = len(form_ids)

            # The room left: how many forms people can check, self.room (50), minus the forms already in the sample.
            room_left = self.room - len(sampled)

            # How many we take: min() gives the smallest of SAMPLE (4), the list's length, and the room left.
            how_many = min(SAMPLE, on_list, room_left)

            # self.pick() picks that many of the kind's forms (spread evenly here, at random with --live), and += adds them to the sample.
            sampled += self.pick(form_ids, how_many)

        # We log how many forms the sample has.
        self.log(f"[6] sample, before anything goes on: {len(sampled)} forms")

        #   Good practice: keep a person checking a few of the model's high-confidence answers of each kind every day, to catch new error patterns the old labels can't show.

        #   Bad practice: trusting high-confidence values for good once thresholds are set: when the documents change, the model can be sure and wrong, and nobody sees it.

        # Step 6:

        # We will group the compared values by segment (kind of form and field).
        compared: ValuesBySegment = {}

        # We go through the sampled forms, in their order.
        for form_id in sampled:
            # We go through the form's values, readings[form_id], one by one.
            for value in readings[form_id]:
                # doubtful() gives the values of this form that a person must check anyway.
                must_check = doubtful(readings[form_id], thresholds)

                # If a person checks this value anyway, it tells us nothing about the values that go on by themselves, so we skip it (continue).
                if value in must_check:
                    continue

                # The value would go on by itself, so it joins its segment's list.
                #   compared.setdefault(...)  the list of the value's
                #                             segment; made, empty, if it
                #                             isn't there
                #   value.segment             its kind of form and field
                #   .append(value)            adds the value to that list
                compared.setdefault(value.segment, []).append(value)

        # We go through each segment, with its values.
        #   (kind, name)      takes a segment apart: "handwritten", "since"
        #   values            the sampled values of that segment
        #   compared.items()  pairs: a segment and its list of values
        for (kind, name), values in compared.items():
            # We start an empty list, wrong, for the values that don't match the paper.
            wrong = []

            # We go through the segment's values one by one.
            for value in values:
                # self.look_up() gives what the person saw on the paper; it asks the person only the first time.
                on_paper = self.look_up(value)

                # self.labels.add() keeps the label, such as (0.93, False), and returns whether the value was right.
                right = self.labels.add(value, on_paper)

                # If the value was not right, we append it to wrong.
                if not right:
                    wrong.append(value)

            # We go through the wrong values, to log each one.
            for value in wrong:
                # shown() writes what the model read as text: "2008-05".
                read_as = shown(value.value)

                # self.look_up() gives what is on the paper again; the person isn't asked twice.
                on_paper = self.look_up(value)

                # shown() writes what is on the paper as text: "2003-05".
                paper_text = shown(on_paper)

                # We log the wrong value: "wrong: F-2758 since 2008-05 (0.93), on paper 2003-05".
                #   {value.confidence:.2f}  how sure it was, two decimals
                self.log(f"    wrong: {value.form_id} {name} {read_as} ({value.confidence:.2f}), on paper {paper_text}")

            # TOO_MANY (2) wrong in one field is no chance: the segment starts again, so the threshold goes and people check all.
            if len(wrong) >= TOO_MANY:
                # labels.start_again(segment, keep) keeps only today's labels of this segment.
                #   (kind, name)  the segment, as a pair again
                #   len(values)   how many labels to keep: the newest ones,
                #                 one for each value compared just now
                self.labels.start_again((kind, name), len(values))

                # We log that people check all of this field on this kind of form.
                self.log(f"    {name}, {kind}: {len(wrong)} of {len(values)} wrong, people check all")

        # We return the numbers of the sampled forms as a set.
        #   *sampled  lays the items of the list out one by one
        #   {...}     makes a set of them: each number once
        return {*sampled}

    def day(self, readings: Readings) -> Day:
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
            # Where people check every value, each one is a label.
            # A queue holds only a field's doubtful values: what they find
            # there would make the field look worse than it is.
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
        found = []
        for form_id, values in went_on.items():
            # A value is wrong when same() finds it differs from what loan_forms.on_paper() says the paper holds.
            for v in readings[form_id]:
                if not same(values[v.field], loan_forms.on_paper(form_id, v.field)):
                    found.append(v)
        return found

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
