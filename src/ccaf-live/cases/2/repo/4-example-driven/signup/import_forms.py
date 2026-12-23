"""
C2.4 · The club's import: runs the function over real forms and finds results that can't be right

For these forms nobody has written down a result, so this check uses what must be true of any result: a value that is
gone has an error, a date is a real day made of the three numbers that were typed, an address looks like one, a name is
the name that was typed. The import reads the fields dateOfBirth, email, name and errors. A warning under any other name
is read by nobody.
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
    # Step 7: Try the function on real forms. The cases hold what somebody thought of; real input holds more.
    # A form with a result that can't be right gets its expected result written down: it is the next case.
    done: dict[str, list[str]] = {"clean": [], "ask again": [], "wrong": []}
    for form in forms:
        record, name = call(function, form), str(form.get("name") or "").strip()
        if wrong := doubts(form, record):
            done["wrong"].append(f"{name}: {'; '.join(wrong)}")
        elif record.get("errors"):
            done["ask again"].append(f"{name}: {'; '.join(record['errors'])}")
        else:
            done["clean"].append(name)
    return done
