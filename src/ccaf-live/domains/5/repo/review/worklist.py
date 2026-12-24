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


def worklist(checks: list[Check], room: int) -> tuple[list[Check], list[Check]]:
    """(today, waiting)"""
    # Step 7: Fit the list to limited reviewer capacity: the sample first, then the oldest day, riskiest first.
    #
    #   People can check 50 forms a day, and opening a form is what takes the time. Every form with a value of low model confidence goes to human review, but limited reviewer capacity sets how many fit: when more forms are doubtful than fit, the list decides which come first.
    #
    #   Good practice: when reviewers can't check everything, order the doubtful items by priority and let the rest wait; never lower a threshold to make the list fit.
    #   Bad practice: sending on unchecked what doesn't fit today, as old_rule.py does, or lowering the threshold: Claude's doubtful values go on with nobody looking.
    #
    #   What has no room waits for the next day; no threshold is lowered to make it fit, and nothing goes on unchecked: worklist(checks, room) returns today's list and the forms that wait.
    # Sorted by (not sampled, came_on, -risk, form_id): the sample watches all that goes on, and risk is how many wrong values to expect.
    order = sorted(checks, key=lambda check: (not check.sampled, check.came_on, -check.risk, check.form_id))
    # order[:room] is today's list, as long as the reviewers' day; order[room:] waits, and is not sent on unchecked.
    return order[:room], order[room:]


def note(check: Check) -> str:
    """What the person gets with the form."""
    return "\n".join([f"{check.form_id}, {check.values[0].kind}: check {len(check.to_check)} of {len(check.values)} values",
                      *(f"  {v.field} {shown(v.value)} ({why})" for v, why in check.to_check.items())])
