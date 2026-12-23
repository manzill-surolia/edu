# Run 2, version 1: written from the three examples, and right for all three.
# Its mistake: for a date it looks at the day only (32 is refused, month 13 isn't).

import re


def transform_user_data(data):
    result, errors = {}, []

    if data.get("dateOfBirth"):
        typed = data["dateOfBirth"].strip()
        found = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", typed)
        if found and 1 <= int(found[1]) <= 31:
            result["dateOfBirth"] = f"{found[3]}-{found[2]}-{found[1]}"
        else:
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
