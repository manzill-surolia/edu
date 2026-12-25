"""Read one loan form into fields, with a confidence for each field.

The confidence is what Claude says about its own reading.
  - Here it is only written down.
  - What it is worth is measured in calibration.py,
    with forms that people have read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from agent.answers import ask_in_shape, shape
from backend import bank
from backend.loan_forms import Form

FIELDS = ("name", "amount", "income", "since")


def sure(kind: str) -> dict:
    """One field: its value or null, and a confidence. A schema can't limit a number to 0 to 1, so code checks that."""
    return shape(value={"type": [kind, "null"]}, confidence={"type": "number"})


FORM = shape(name=sure("string"), amount=sure("integer"), income=sure("integer"), since=sure("string"))

READ = """You read one loan form of Reedmoor Bank, a small bank. The message has the text of the form. Forms on paper went \
through a scanner first.

Return the customer's name, the amount of the loan, the income a month, and since when the customer has this job, as YYYY-MM. Amounts \
are whole dollars. If the form gives the income a year, divide it by 12. If a value is not on the form, or can't be read, return null.

Give each field its own confidence from 0 to 1: how sure you are that this value is what the customer has written.
0.95 and more: clear, and nothing on the form speaks against it.
0.80 to 0.95: readable, with a small doubt.
0.60 to 0.80: a part is hard to read, or two places on the form don't agree.
Below 0.60: mostly a guess."""


@dataclass(frozen=True)
class Value:
    """One field of one form, as Claude has read it."""
    form_id: str
    kind: str
    field: str
    value: str | int | None
    confidence: float

    @property
    def segment(self) -> tuple[str, str]:
        return self.kind, self.field


def usable(field: str, part) -> tuple[str | int | None, float]:
    """(value, confidence). What has the wrong form becomes (None, 0.0), and that always goes to a person."""
    part = part if isinstance(part, dict) else {}
    value, confidence = part.get("value"), part.get("confidence")
    if field in ("amount", "income"):
        good = type(value) is int and value > 0
    elif field == "since":
        good = isinstance(value, str) and bool(re.fullmatch(r"[12][0-9]{3}-(0[1-9]|1[0-2])", value)) and value <= bank.today()
    else:
        good = isinstance(value, str) and bool(value.strip())
    return (value, float(confidence)) if good and type(confidence) in (int, float) and 0 <= confidence <= 1 else (None, 0.0)


#   Good practice: ask the model for a value and a confidence for each field in a fixed shape, and check both in code, so only the doubtful value goes to a person.

#   Bad practice: asking for one confidence per form: either the whole form goes to a person for one unsure field, or a wrong field goes on unchecked.

# read_form(): has the model read one loan form, field by field.
#   def read_form(...)  makes a function with this name
#   client              the connection to the model
#   form: Form          input: one loan form: its number, kind and text
#   -> list[Value]      returns one Value for each of the four fields:
#                       the value, and how sure the model is of it
def read_form(client, form: Form) -> list[Value]:
    # Step 2:

    # One call to the model: its answer as a dict, or an empty dict.
    #   ask_in_shape(...)  sends the form; gives the answer, or None
    #   client             the connection to the model
    #   READ               the instructions: a confidence for each field
    #   form.text          the text of the form, all that the model gets
    #   FORM               the shape of the answer: for each field a
    #                      value and a confidence
    #   or {}              an empty dict when nothing usable came back
    answer = ask_in_shape(client, READ, form.text, FORM) or {}

    # We start an empty list, values, for one Value per field.
    values = []

    # We go through the four fields: "name", "amount", "income", "since".
    for field in FIELDS:
        # answer.get(field) gives the model's part for this field, {"value": 6200, "confidence": 0.95}, or None when it has none.
        part = answer.get(field)

        # usable() checks the part in code and gives back a pair; we take it apart into two names.
        #   value, confidence   two names filled at once from the pair
        #   usable(field, ...)  (6200, 0.95), or (None, 0.0) when the
        #                       part has the wrong form
        value, confidence = usable(field, part)

        # We append one Value: the form's number, its kind, the field, the value, and how sure the model is of it.
        values.append(Value(form.form_id, form.kind, field, value, confidence))

    # We return the four Values, in the order of FIELDS.
    return values
