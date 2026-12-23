# Run 2, version 2: after the failing case came back. Python's own calendar now decides whether a date exists.
# Only the date part changed, so the three examples still pass.

import re
from datetime import datetime


def transform_user_data(data):
    result, errors = {}, []

    if data.get("dateOfBirth"):
        typed = data["dateOfBirth"].strip()
        try:
            result["dateOfBirth"] = datetime.strptime(typed, "%d/%m/%Y").date().isoformat()
        except ValueError:
            result["dateOfBirth"] = None
            errors.append(f"Invalid date: {typed}")

    if data.get("email"):
        email = data["email"].strip()
        if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            result["email"] = email
        else:
            result["email"] = None
            errors.append("Invalid email format")

    if data.get("name"):
        result["name"] = data["name"].strip()

    if errors:
        result["errors"] = errors
    return result
