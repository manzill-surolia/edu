"""Signing in."""
from teamcal import config
from teamcal.passwords import matches
from teamcal.user_service import UserService


def sign_in(db, user_id, password):
    user = UserService(db).get(user_id)
    # TODO: lock the account after five wrong passwords
    if not matches(password, user):
        raise PermissionError("wrong password")
    return {"user": user, "minutes": config.SESSION_MINUTES}
