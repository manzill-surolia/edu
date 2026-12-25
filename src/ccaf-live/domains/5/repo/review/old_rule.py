"""The rule as it was: one average for everything, one threshold for all.

It runs with scripted replies only.
  - It gets the same readings as the new one: only the rule differs.
  - What people have no time for goes on unchecked.
"""

from __future__ import annotations

from context.case_facts import quiet
from review.calibration import Labels, accuracy
from review.read_form import Value

ONE_THRESHOLD = 0.90

# Names for the types below, from the inside out.
# The values read from one form, in a list.
Values = list[Value]

# Each form -> its values: {"F-2758": [value, value, value, value]}
Readings = dict[str, Values]

# Each form -> its fields and values: {"F-2758": {"income": 6200}}
WentOn = dict[str, dict]

# What old_day() returns: how many forms were flagged, and what went on.
FlaggedAndWentOn = tuple[int, WentOn]


#   Good practice: check the model's accuracy for each field and each kind of document, not one overall average, because a good average can hide a field that is often wrong.

#   Bad practice: one average and one cut-off for every field, as ONE_THRESHOLD does: reviewers spend time on fields that are always right, and the weak field slips through.

# old_day(): one day by the old rule: one threshold for every field.
#   def old_day(...)     makes a function with this name
#   readings: Readings   input: each form -> its values, as read today
#   labels: Labels       input: the labelled values, for the average
#   person               input: a function; person(form_id, field)
#                        returns what stands on the paper
#   room: int            input: how many forms people can check, 50
#   log=quiet            where the log goes; quiet writes it nowhere
#   -> FlaggedAndWentOn  returns two things: how many forms have a
#                        value for a person, and what the loan
#                        system gets: form -> field -> value
def old_day(readings: Readings, labels: Labels, person, room: int, log=quiet) -> FlaggedAndWentOn:
    # Step 1:

    # A short for loop with a test: the forms with any value under 0.90.
    #   [form_id for ...]             the new list holds form numbers
    #   for form_id, values in ...    takes each pair apart into two names
    #   readings.items()              pairs: a form's number and its values
    #   any(... for v in values)      true when at least one value passes
    #   v.confidence < ONE_THRESHOLD  the test: less sure than 0.90
    flagged = [form_id for form_id, values in readings.items() if any(v.confidence < ONE_THRESHOLD for v in values)]

    # People have room for 50 forms, so only the least sure are checked.
    #   sorted(flagged, key=...)   the flagged forms in a new order
    #   lambda form_id: ...        a small function: the sort key of a form
    #   min(v.confidence for ...)  the lowest confidence on that form
    #   [:room]                    a slice: the first 50 (room) of them;
    #                              the other flagged forms go on unchecked
    least_sure = sorted(flagged, key=lambda form_id: min(v.confidence for v in readings[form_id]))[:room]

    # We log one average over all labelled values: "600 labelled values: 95% right".
    #   labels.everything()  the labels of every field and kind of form
    #   len(...)             how many there are: 600
    #   accuracy(...)        the share that was right: 0.95
    #   :.0%                 writes it as a percentage: "95%"
    log(f"[1] {len(labels.everything())} labelled values: {accuracy(labels.everything()):.0%} right")

    # We log today's forms and how many are flagged: "500 forms today, 189 with a value under 0.90".
    #   len(readings)  how many forms were read today
    #   len(flagged)   how many of them are flagged
    #   :.2f           writes the threshold with two decimals: "0.90"
    log(f"[1] {len(readings)} forms today, {len(flagged)} with a value under {ONE_THRESHOLD:.2f}")

    # A list inside a list: the flagged forms whose only doubtful value is the name.
    #   [form_id for ... if ...]  goes through the flagged forms; keeps
    #                             a form when the test is true
    #   [v.field for v in ...]    the inner list: the names of this
    #                             form's fields under 0.90
    #   == ["name"]               the test: that list is just ["name"]
    only_name = [form_id for form_id in flagged if [v.field for v in readings[form_id] if v.confidence < ONE_THRESHOLD] == ["name"]]

    # We log how many of the flagged forms have only a doubtful name.
    log(f"    in {len(only_name)} of them it is only the name")

    # We log how many forms people check, and how many flagged forms go on unchecked (the subtraction).
    log(f"    people check the {len(least_sure)} least sure, the other {len(flagged) - len(least_sure)} go on")

    # A dict inside a dict: what the loan system gets for every form.
    #   {form_id: {...} for ...}    each form's number -> its fields
    #   {v.field: v.value for ...}  the inner dict: each field -> its
    #                               value, {"income": 6200}
    #   for form_id, values in ...  takes each pair apart into two names
    went_on = {form_id: {v.field: v.value for v in values} for form_id, values in readings.items()}

    # For each doubtful value on a checked form, the person's reading replaces the model's.
    #   (v for form_id in least_sure ...)   goes through the checked forms
    #   for v in readings[form_id]          then through a form's values
    #   if v.confidence < ONE_THRESHOLD     keeps the values under 0.90
    #   person(value.form_id, value.field)  what stands on the paper
    #   went_on[...][...] = ...             replaces the model's value
    for value in (v for form_id in least_sure for v in readings[form_id] if v.confidence < ONE_THRESHOLD):
        went_on[value.form_id][value.field] = person(value.form_id, value.field)

    # We return two things: the number of flagged forms, and what the loan system gets.
    return len(flagged), went_on
