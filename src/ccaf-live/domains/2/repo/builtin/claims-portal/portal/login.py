"""Who may use the portal, and for how long before they have to sign in again."""

MINUTES = 30
TEAM = {"priya", "tomas", "lena"}


def sign_in(name, minute):
    if name not in TEAM:
        raise PermissionError(f"{name} has no account")
    return {"name": name, "until": minute + MINUTES}


def still_in(session, minute):
    return minute <= session["until"]
