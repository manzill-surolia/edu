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
    # Step 1: Flag by one threshold for every field, the old way.
    #   Why: a good average hides where Claude is sure and wrong.
    #   - The same threshold for a name and a handwritten income.
    #   - It asks people where Claude is only careful.
    flagged = [form_id for form_id, values in readings.items() if any(v.confidence < ONE_THRESHOLD for v in values)]
    least_sure = sorted(flagged, key=lambda form_id: min(v.confidence for v in readings[form_id]))[:room]
    log(f"[1] {len(labels.everything())} labelled values: {accuracy(labels.everything()):.0%} right")
    log(f"[1] {len(readings)} forms today, {len(flagged)} with a value under {ONE_THRESHOLD:.2f}")
    only_name = [form_id for form_id in flagged if [v.field for v in readings[form_id] if v.confidence < ONE_THRESHOLD] == ["name"]]
    log(f"    in {len(only_name)} of them it is only the name")
    log(f"    people check the {len(least_sure)} least sure, the other {len(flagged) - len(least_sure)} go on")

    went_on = {form_id: {v.field: v.value for v in values} for form_id, values in readings.items()}
    for value in (v for form_id in least_sure for v in readings[form_id] if v.confidence < ONE_THRESHOLD):
        went_on[value.form_id][value.field] = person(value.form_id, value.field)
    return len(flagged), went_on
