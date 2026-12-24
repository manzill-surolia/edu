"""Is this a member, and is the password right?"""

from accounts.passwords import matches
from accounts.sessions import open_session
from accounts.users import find_by_email


def sign_in(email, password):
    """The id of a new session, or None. It doesn't say which of the two was wrong."""
    user = find_by_email(email)
    if user is None or user["closed"]:
        return None
    if not matches(password, user["password_hash"]):
        return None
    return open_session(user["id"])
