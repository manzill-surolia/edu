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

    # We start an empty list, flagged, for the forms with any value under 0.90.
    flagged = []

    # We go through every form of the day, with its values.
    #   for form_id, values  takes each pair apart into two names
    #   readings.items()     pairs: a form's number and its values
    for form_id, values in readings.items():
        # We go through the form's values one by one.
        for value in values:
            # If the value is under ONE_THRESHOLD (0.90), the form is flagged.
            if value.confidence < ONE_THRESHOLD:
                # We append the form's number to flagged.
                flagged.append(form_id)

                # One value under 0.90 is enough, so we stop looking at this form's values (break).
                break

    # People have room for 50 forms, so only the least sure are checked.
    #   sorted(flagged, key=...)   the flagged forms in a new order
    #   lambda form_id: ...        a small function: the sort key of a form
    #   min(v.confidence for ...)  the lowest confidence on that form
    #   [:room]                    a slice: the first 50 (room) of them;
    #                              the other flagged forms go on unchecked
    least_sure = sorted(flagged, key=lambda form_id: min(v.confidence for v in readings[form_id]))[:room]

    # We count the labels of every field and kind of form: labels.everything() gives them in one list, and len() counts them: 600.
    labelled = len(labels.everything())

    # The mistake: accuracy() makes one share that was right for all fields and kinds of form together, 0.95, and a field that is often wrong hides in it.
    right_share = accuracy(labels.everything())

    # We log the one average over all labelled values: "600 labelled values: 95% right".
    #   :.0%  writes the share as a percentage: "95%"
    log(f"[1] {labelled} labelled values: {right_share:.0%} right")

    # We log today's forms and how many are flagged: "500 forms today, 189 with a value under 0.90".
    #   len(readings)  how many forms were read today
    #   len(flagged)   how many of them are flagged
    #   :.2f           writes the threshold with two decimals: "0.90"
    log(f"[1] {len(readings)} forms today, {len(flagged)} with a value under {ONE_THRESHOLD:.2f}")

    # We start an empty list, only_name, for the flagged forms whose only doubtful value is the name.
    only_name = []

    # We go through the flagged forms, in their order.
    for form_id in flagged:
        # We start an empty list for the names of this form's fields under 0.90.
        unsure_fields = []

        # We go through the form's values, readings[form_id], one by one.
        for value in readings[form_id]:
            # If the value is under ONE_THRESHOLD (0.90), we append its field's name, "name" or "income", to unsure_fields.
            if value.confidence < ONE_THRESHOLD:
                unsure_fields.append(value.field)

        # If that list is just ["name"], we append the form's number to only_name.
        if unsure_fields == ["name"]:
            only_name.append(form_id)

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

    # We go through the checked forms, the least sure first.
    for form_id in least_sure:
        # We go through the form's values one by one.
        for value in readings[form_id]:
            # If the value is under 0.90, person() gives what stands on the paper, and it replaces the model's value in went_on[form][field].
            if value.confidence < ONE_THRESHOLD:
                went_on[value.form_id][value.field] = person(value.form_id, value.field)

    # We return two things: the number of flagged forms, and what the loan system gets.
    return len(flagged), went_on
