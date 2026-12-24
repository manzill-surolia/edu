"""
The club's import: the function over real forms, and results that are wrong.

No result is written down for these forms, so it checks any result:
  - a value that is gone has an error;
  - a date is a real day made of the three numbers that were typed;
  - an address looks like one, and a name is the name that was typed.
  - The import reads dateOfBirth, email, name and errors; nothing else.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from checks.run_code import call, plain

FIELDS = ("dateOfBirth", "email", "name")
FORMS_FILE = Path(__file__).with_name("forms.json")


def load_forms() -> list[dict]:
    return json.loads(FORMS_FILE.read_text(encoding="utf-8"))


def real_day(typed: str, iso: str) -> bool:
    """Is this ISO date in the calendar, and is it the day, month and year that were typed?"""
    parts = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso)
    try:
        date(*map(int, parts.groups()) if parts else (0, 0, 0))
    except ValueError:
        return False
    return [int(n) for n in re.findall(r"\d+", typed)] == [int(n) for n in reversed(parts.groups())]


def doubts(form: dict, record: object) -> list[str]:
    """What can't be right in this record. An empty list means nothing was found, not that all is well."""
    if isinstance(record, Exception):
        return [f"no record, {type(record).__name__}"]
    if not isinstance(record, dict):
        return [f"no record, but {plain(record)}"]
    found, errors = [], record.get("errors") or []
    if not (isinstance(errors, list) and all(isinstance(e, str) for e in errors)):
        return [f"errors is {plain(errors)}"]
    typed_values = {name: str(form.get(name) or "").strip() for name in FIELDS}
    gone = [name for name, typed in typed_values.items() if typed and record.get(name) is None]
    if len(gone) > len(errors) or "name" in gone:  # each lost value needs an error of its own; a name is never refused
        found.append(f"gone without an error for it: {', '.join(gone)}")
    for name, typed in typed_values.items():
        value = record.get(name)
        if not typed or value is None:
            continue
        if not isinstance(value, str) or value != value.strip():
            found.append(f"{name} is {plain(value)}")
        elif name == "dateOfBirth" and not real_day(typed, value):
            found.append(f"{typed} became {value}, not the day that was typed")
        elif name == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            found.append(f"{value} was saved as a good address")
        elif name != "dateOfBirth" and value != typed and (name, value.lower()) != ("email", typed.lower()):
            found.append(f"{typed} became {value}")  # "Jan De Vries" is not his name; an address in small letters is fine
    return found


def import_forms(function, forms: list[dict]) -> dict[str, list[str]]:
    # Step 7: Try the function on real forms; a wrong one is the next test case, for future regression testing.
    #
    #   The four cases hold what somebody thought of, the club's 8 forms hold more, such as 31/02/2010 and 1979-08-30; a form whose result can't be right is the next case to write down in examples/cases.json.
    #
    #   Good practice: try Claude's code on real data too, and add each wrong result as a new test case, so every later version is checked against it.
    #   Bad practice: trusting the code because the few examples pass: real input such as 31/02/2010 was never tested, and the same bug can come back in a later version.
    #
    #   No result is written down for these forms, so any result is checked for what can't be right: import_forms(function, forms) sorts them into clean, ask again and wrong.
    done: dict[str, list[str]] = {"clean": [], "ask again": [], "wrong": []}
    # call(function, form) runs the function on one form, and doubts(form, record) finds what can't be right in the result.
    for form in forms:
        record, name = call(function, form), str(form.get("name") or "").strip()
        # A doubt makes the form wrong; an error that the function gave itself means the club asks that person again.
        if wrong := doubts(form, record):
            done["wrong"].append(f"{name}: {'; '.join(wrong)}")
        elif record.get("errors"):
            done["ask again"].append(f"{name}: {'; '.join(record['errors'])}")
        else:
            done["clean"].append(name)
    return done
