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


def old_day(readings: dict[str, list[Value]], labels: Labels, person, room: int, log=quiet) -> tuple[int, dict[str, dict]]:
    """(forms with a value for a person, what the loan system gets at the end of the day: form -> field -> value)"""
    # Step 1: The old way: aggregate accuracy metrics, and one threshold for every field and kind of form.
    #
    #   An overall average of 95% right looks fine, but the income on handwritten forms is right only 60% of the time: aggregate accuracy metrics may mask poor performance on specific document types or fields. One threshold of 0.90 then sends forms to a person for names that were always right, while wrong values that Claude rated above 0.90 go on unchecked.
    #
    #   Good practice: check Claude's accuracy for each field and each kind of document, not one overall average, because a good average can hide a field that is often wrong.
    #   Bad practice: one average and one cut-off for every field, as ONE_THRESHOLD does: reviewers spend time on fields that are always right, and the weak field slips through.
    #
    #   There is no fix in this step: it only shows the problem, and Steps 2 to 7 are the fix. old_day(readings, labels, person, room, log) flags every form with a value under ONE_THRESHOLD, and people check only the least sure.
    # Every form with any value under ONE_THRESHOLD (0.90) is flagged, whatever its field or kind of form.
    flagged = [form_id for form_id, values in readings.items() if any(v.confidence < ONE_THRESHOLD for v in values)]
    # People have room for `room` forms, so only the least sure are checked; the other flagged forms go on unchecked.
    least_sure = sorted(flagged, key=lambda form_id: min(v.confidence for v in readings[form_id]))[:room]
    # accuracy(labels.everything()) is one average over all labelled values, which hides the bad segments.
    log(f"[1] {len(labels.everything())} labelled values: {accuracy(labels.everything()):.0%} right")
    log(f"[1] {len(readings)} forms today, {len(flagged)} with a value under {ONE_THRESHOLD:.2f}")
    # Count the flagged forms whose only doubtful value is the name.
    only_name = [form_id for form_id in flagged if [v.field for v in readings[form_id] if v.confidence < ONE_THRESHOLD] == ["name"]]
    log(f"    in {len(only_name)} of them it is only the name")
    log(f"    people check the {len(least_sure)} least sure, the other {len(flagged) - len(least_sure)} go on")

    went_on = {form_id: {v.field: v.value for v in values} for form_id, values in readings.items()}
    for value in (v for form_id in least_sure for v in readings[form_id] if v.confidence < ONE_THRESHOLD):
        went_on[value.form_id][value.field] = person(value.form_id, value.field)
    return len(flagged), went_on
