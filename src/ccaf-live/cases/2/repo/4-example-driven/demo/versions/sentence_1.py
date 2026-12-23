# Run 1, version 1: what the scripted Claude makes of the sentence alone. Dates and addresses are handled.
# The spaces stay, because nothing strips them. A bad address stops the function with an error.

import re
from datetime import datetime


def transform_user_data(data):
    result = dict(data)
    result["dateOfBirth"] = datetime.strptime(data["dateOfBirth"], "%d/%m/%Y").strftime("%Y-%m-%d")
    if not re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+", data["email"]):
        raise ValueError("Invalid email address")
    return result
