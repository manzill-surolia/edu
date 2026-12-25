"""The list for the people who check: as long as their day, riskiest first.

Opening a form takes the time, not reading one value more.
  - So the list counts forms, and a form stands on it once.
  - A form that has no room waits for the next day.
    It does not go on unchecked.
"""

from __future__ import annotations

from dataclasses import dataclass

from review.read_form import Value

ROOM = 50  # forms that people can check in a day


def shown(value) -> str:
    return "nothing" if value is None else f"${value:,}" if isinstance(value, int) else value


@dataclass
class Check:
    """One form that a person takes out, and the values to compare."""
    values: list[Value]  # the whole form
    to_check: dict[Value, str]  # value -> why a person looks at it
    risk: float  # how many wrong values to expect
    came_on: int  # the day, as a number
    sampled: bool = False

    @property
    def form_id(self) -> str:
        return self.values[0].form_id


# Names for the types below, from the inside out.
# Several forms to check, in a list.
Checks = list[Check]

# Two such lists: (today's list, the forms that wait).
TodayAndWaiting = tuple[Checks, Checks]


#   Good practice: when reviewers can't check everything, order the doubtful items by priority and let the rest wait; never lower a threshold to make the list fit.

#   Bad practice: sending on unchecked what doesn't fit today, as old_rule.py does, or lowering the threshold: the model's doubtful values go on with nobody looking.

# worklist(): orders the forms to check, and cuts the list to fit the day.
#   def worklist(...)   makes a function with this name
#   checks: Checks      input: the forms with a value to check
#   room: int           input: how many forms people can check, 50
#   -> TodayAndWaiting  returns two lists: today's, and the forms
#                       that wait
def worklist(checks: Checks, room: int) -> TodayAndWaiting:
    # Step 7:

    # The forms in the order people take them: the sample, the oldest, the riskiest.
    #   sorted(checks, key=...)  a new list, ordered by each form's key
    #   lambda check: (...)      a small function: the sort key of one form
    #   not check.sampled        False for a sampled form; False sorts
    #                            before True, so the sample comes first
    #   check.came_on            the day it came on the list: oldest first
    #   -check.risk              the minus turns the order: high risk first
    #   check.form_id            the form's number, when the rest is equal
    order = sorted(checks, key=lambda check: (not check.sampled, check.came_on, -check.risk, check.form_id))

    # Two slices: we return today's list, and the forms that wait.
    #   order[:room]  the first 50 (room) forms: today's list
    #   order[room:]  all after them: they wait for the next day,
    #                 and are not sent on unchecked
    #   return A, B   gives back both lists, as a pair
    return order[:room], order[room:]


def note(check: Check) -> str:
    """What the person gets with the form."""
    return "\n".join([f"{check.form_id}, {check.values[0].kind}: check {len(check.to_check)} of {len(check.values)} values",
                      *(f"  {v.field} {shown(v.value)} ({why})" for v, why in check.to_check.items())])
