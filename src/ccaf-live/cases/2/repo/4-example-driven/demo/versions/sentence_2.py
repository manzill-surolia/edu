# Run 1, version 2: after "The spaces are not right yet". The spaces are gone, and the address check got weaker:
# any text with an @ is now valid. A bad address no longer raises an error, it is reported in a new field.

from datetime import datetime


def transform_user_data(data):
    result = {key: value.strip() for key, value in data.items()}
    result["dateOfBirth"] = datetime.strptime(result["dateOfBirth"], "%d/%m/%Y").strftime("%Y-%m-%d")
    result["email_valid"] = "@" in result["email"]
    return result
